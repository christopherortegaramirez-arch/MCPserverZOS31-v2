"""
================================================================================
MCP z/OS BRIDGE v2 - DAEMON.PY (TRANSPORT LAYER: PERSISTENT SSH CHANNEL)
================================================================================
Responsibility: Lifecycle of the SSH transport to z/OS UNIX System Services.
- Loads OpenSSH keys and unencrypted PuTTY (.ppk) keys in memory.
- Keeps one shared transport alive with protocol-level keep-alive.
- Reconnects with bounded retries before raising ConnectionError.
- Never writes to stdout; every event goes through audit.py.
================================================================================
"""

import base64
import io
import logging
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Iterable, Optional, Tuple

import paramiko
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from audit import audit_event
from config import settings

logger = logging.getLogger("mcp_zos_audit")

READ_CHUNK = 32768
POLL_INTERVAL = 0.05


def _parse_ppk_unencrypted(file_path: Path) -> paramiko.RSAKey:
    """Converts an unencrypted PuTTY (.ppk v2/v3, RSA) key into a paramiko key."""
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    pub_lines = []
    priv_lines = []
    mode = None
    is_encrypted = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("Encryption:"):
            if "none" not in stripped.lower():
                is_encrypted = True
        elif stripped.startswith("Public-Lines:"):
            mode = "pub"
            continue
        elif stripped.startswith("Private-Lines:"):
            mode = "priv"
            continue
        elif stripped.startswith("Private-MAC:"):
            mode = None
            continue

        if mode == "pub":
            pub_lines.append(stripped)
        elif mode == "priv":
            priv_lines.append(stripped)

    if is_encrypted:
        raise ValueError("Passphrase-protected PPK keys are not supported.")

    pub_bytes = base64.b64decode("".join(pub_lines))
    priv_bytes = base64.b64decode("".join(priv_lines))

    def _read_mpint(stream: io.BytesIO) -> int:
        length_bytes = stream.read(4)
        if len(length_bytes) < 4:
            raise ValueError("Corrupted mpint field in PPK key.")
        length = struct.unpack(">I", length_bytes)[0]
        return int.from_bytes(stream.read(length), byteorder="big")

    def _read_string(stream: io.BytesIO) -> bytes:
        length_bytes = stream.read(4)
        if len(length_bytes) < 4:
            raise ValueError("Corrupted string field in PPK key.")
        length = struct.unpack(">I", length_bytes)[0]
        return stream.read(length)

    pub_stream = io.BytesIO(pub_bytes)
    _read_string(pub_stream)
    e = _read_mpint(pub_stream)
    n = _read_mpint(pub_stream)

    priv_stream = io.BytesIO(priv_bytes)
    d = _read_mpint(priv_stream)
    p = _read_mpint(priv_stream)
    q = _read_mpint(priv_stream)
    iqmp = _read_mpint(priv_stream)

    priv_numbers = rsa.RSAPrivateNumbers(
        p=p,
        q=q,
        d=d,
        dmp1=d % (p - 1),
        dmq1=d % (q - 1),
        iqmp=iqmp,
        public_numbers=rsa.RSAPublicNumbers(e=e, n=n),
    )

    pem_bytes = priv_numbers.private_key().private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )

    return paramiko.RSAKey.from_private_key(io.StringIO(pem_bytes.decode("utf-8")))


def load_private_key(key_path: Path) -> paramiko.PKey:
    """Loads a PuTTY (.ppk) or OpenSSH (RSA, Ed25519, ECDSA) private key."""
    if not key_path.exists():
        raise FileNotFoundError(f"SSH key file not found: {key_path}")

    with open(key_path, "r", encoding="utf-8", errors="replace") as f:
        header = f.readline()

    if "PuTTY-User-Key-File" in header:
        return _parse_ppk_unencrypted(key_path)

    for key_class in (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey):
        try:
            return key_class.from_private_key_file(str(key_path))
        except (paramiko.SSHException, ValueError):
            continue

    raise ValueError(f"Unsupported or invalid SSH key format: {key_path}")


def _drain_channel(channel: paramiko.Channel, timeout: int) -> Tuple[bytes, bytes]:
    """Reads stdout and stderr concurrently until the command exits, so neither window stalls."""
    stdout_chunks = []
    stderr_chunks = []
    deadline = time.monotonic() + timeout

    while True:
        moved = False
        if channel.recv_ready():
            stdout_chunks.append(channel.recv(READ_CHUNK))
            moved = True
        if channel.recv_stderr_ready():
            stderr_chunks.append(channel.recv_stderr(READ_CHUNK))
            moved = True
        if moved:
            continue
        if channel.exit_status_ready():
            break
        if time.monotonic() > deadline:
            raise TimeoutError(f"Command did not finish within {timeout}s.")
        time.sleep(POLL_INTERVAL)

    while channel.recv_ready():
        stdout_chunks.append(channel.recv(READ_CHUNK))
    while channel.recv_stderr_ready():
        stderr_chunks.append(channel.recv_stderr(READ_CHUNK))

    return b"".join(stdout_chunks), b"".join(stderr_chunks)


class SSHDaemon:
    """Shared persistent SSH transport to z/OS USS with keep-alive and bounded reconnection."""

    def __init__(self) -> None:
        self._transport: Optional[paramiko.Transport] = None
        self._lock = threading.RLock()
        self._cached_key: Optional[paramiko.PKey] = None

    def _get_key(self) -> paramiko.PKey:
        if self._cached_key is None:
            self._cached_key = load_private_key(settings.resolved_key_path)
            logger.info("SSH private key loaded in memory.")
        return self._cached_key

    def is_connected(self) -> bool:
        return bool(
            self._transport is not None
            and self._transport.is_active()
            and self._transport.is_authenticated()
        )

    def connect(self) -> None:
        """Opens the transport if it is not already alive. Raises on failure."""
        with self._lock:
            if self.is_connected():
                return

            self._close_transport()
            user = settings.ssh_user
            logger.info(
                "Opening SSH channel to z/OS at %s:%d (user: %s).",
                settings.target_ip, settings.ssh_port, user,
            )

            started = time.monotonic()
            sock = socket.create_connection((settings.target_ip, settings.ssh_port), timeout=settings.ssh_timeout)
            transport = None
            try:
                transport = paramiko.Transport(sock)
                transport.banner_timeout = settings.ssh_banner_timeout
                transport.connect(username=user, pkey=self._get_key())
                if not transport.is_authenticated():
                    raise paramiko.AuthenticationException(f"SSH authentication failed for user '{user}'.")
                transport.set_keepalive(settings.ssh_keepalive_interval)
            except Exception as exc:
                if transport is not None:
                    transport.close()
                sock.close()
                audit_event(action="SSH_CONNECT", user=user, status="FAILED", details=str(exc))
                raise

            self._transport = transport
            duration = round(time.monotonic() - started, 2)
            audit_event(
                action="SSH_CONNECT",
                user=user,
                status="SUCCESS",
                details=f"Connected in {duration}s (keepalive={settings.ssh_keepalive_interval}s)",
            )

    def ensure_connected(self) -> None:
        """Reconnects with bounded retries. Raises ConnectionError when retries are exhausted."""
        if self.is_connected():
            return

        logger.warning("SSH channel is inactive. Starting reconnection attempts.")
        retries = settings.ssh_max_retries
        for attempt in range(1, retries + 1):
            logger.info("Reconnection attempt [%d/%d].", attempt, retries)
            try:
                self.connect()
                logger.info("Reconnected on attempt [%d/%d].", attempt, retries)
                return
            except Exception as exc:
                logger.warning("Attempt [%d/%d] failed: %s", attempt, retries, exc)
                if attempt < retries:
                    time.sleep(settings.ssh_retry_delay)

        message = f"Unable to connect to z/OS after {retries} consecutive attempts."
        audit_event(action="SSH_RETRIES_EXHAUSTED", user=settings.ssh_user, status="CRITICAL", details=message)
        raise ConnectionError(message)

    def warm_up(self) -> None:
        """Opens the transport ahead of the first command. Failures are logged, not raised."""
        try:
            self.ensure_connected()
        except Exception as exc:
            logger.warning("SSH warm-up failed: %s", exc)

    def execute(
        self,
        command: str,
        timeout: Optional[int] = None,
        secrets: Iterable[str] = (),
    ) -> Tuple[int, str, str]:
        """Runs a USS command and returns (rc, stdout, stderr). Values in `secrets` are masked in audit and logs."""
        secret_values = [s for s in secrets if s]
        self.ensure_connected()

        transport = self._transport
        if transport is None or not transport.is_active():
            raise ConnectionError("SSH transport is not available.")

        user = settings.ssh_user
        started = time.monotonic()
        channel = transport.open_session()
        try:
            channel.exec_command(command)
            stdout_bytes, stderr_bytes = _drain_channel(channel, timeout or settings.ssh_timeout)
            rc = channel.recv_exit_status()
        except Exception as exc:
            audit_event(
                action="EXEC_COMMAND",
                user=user,
                command=command,
                status="FAILED",
                details=f"Execution error: {exc}",
                secrets=secret_values,
            )
            raise
        finally:
            channel.close()

        duration = round(time.monotonic() - started, 3)
        audit_event(
            action="EXEC_COMMAND",
            user=user,
            command=command,
            rc=rc,
            status="SUCCESS" if rc == 0 else f"RC_{rc}",
            details=f"Duration: {duration}s | stdout bytes: {len(stdout_bytes)}",
            secrets=secret_values,
        )
        return (
            rc,
            stdout_bytes.decode("utf-8", errors="replace"),
            stderr_bytes.decode("utf-8", errors="replace"),
        )

    def _close_transport(self) -> None:
        if self._transport is not None:
            try:
                self._transport.close()
            except Exception as exc:
                logger.debug("Ignored error while closing transport: %s", exc)
            self._transport = None

    def close(self) -> None:
        """Graceful shutdown of the SSH session."""
        with self._lock:
            if self._transport is None:
                return
            logger.info("Closing SSH session with z/OS.")
            self._close_transport()
            audit_event(action="SSH_DISCONNECT", user=settings.ssh_user, status="SUCCESS", details="SSH session closed.")


daemon = SSHDaemon()
