"""
================================================================================
MCP z/OS BRIDGE v2 - AUDIT.PY (CROSS-CUTTING LAYER: AUDIT TRAIL)
================================================================================
Responsibility: Writes the audit trail of SSH operations and MCP tool calls.
Callers decide what to audit; this module only formats and writes.

Rules:
- Never write to stdout: FastMCP uses it for the JSON-RPC transport.
- Output goes to one rotating file per startup inside logs/ and to stderr.
- Nothing is configured on import. Call init_audit() once at server startup;
  audit_event() also initializes lazily on first use.
- Secrets are masked centrally before any text reaches a handler.
================================================================================
"""

import logging
import sys
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterable, Optional

from config import settings

LOGGER_NAME = "mcp_zos_audit"
MASK = "********"

_setup_lock = threading.Lock()
_configured = False


def build_startup_log_path(base_path: Path, started_at: datetime) -> Path:
    """Returns the log file name for one startup, stamped with its start time."""
    stamp = started_at.strftime("%Y%m%d_%H%M%S")
    return base_path.with_name(f"{base_path.stem}_{stamp}{base_path.suffix}")


def init_audit() -> logging.Logger:
    """Attaches the file and stderr handlers once. Safe to call repeatedly."""
    global _configured
    logger = logging.getLogger(LOGGER_NAME)

    with _setup_lock:
        if _configured:
            return logger

        formatter = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        log_path = build_startup_log_path(settings.resolved_audit_log_path, datetime.now())
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            filename=str(log_path),
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        stderr_handler = logging.StreamHandler(sys.stderr)

        level = getattr(logging, settings.log_level)
        for handler in (file_handler, stderr_handler):
            handler.setLevel(level)
            handler.setFormatter(formatter)
            logger.addHandler(handler)

        logger.setLevel(level)
        logger.propagate = False
        _configured = True

    return logger


_registered_secrets: set[str] = set()


def register_secret(value: Optional[str]) -> None:
    """Registers a process-wide secret so unhandled-error logs mask it too."""
    if value:
        _registered_secrets.add(value)


def mask_secrets(text: str, secrets: Iterable[str] = ()) -> str:
    """Replaces every known secret in text with a fixed mask."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, MASK)
    return text


def mask_registered_secrets(text: str) -> str:
    """Masks text using every secret registered with register_secret()."""
    return mask_secrets(text, tuple(_registered_secrets))


def audit_event(
    action: str,
    user: str,
    command: Optional[str] = None,
    rc: Optional[int] = None,
    status: str = "SUCCESS",
    details: Optional[str] = None,
    secrets: Iterable[str] = (),
) -> None:
    """Writes one structured audit line. Status decides the log level."""
    logger = init_audit()
    secret_values = [s for s in secrets if s]

    cmd_part = f' CMD="{mask_secrets(command, secret_values)}"' if command else ""
    rc_part = f" RC={rc}" if rc is not None else ""
    details_part = f" DETAILS={mask_secrets(details, secret_values)}" if details else ""
    message = f"[AUDIT] ACTION={action} USER={user} STATUS={status}{rc_part}{cmd_part}{details_part}"

    if status in ("SUCCESS", "OK"):
        logger.info(message)
    elif status == "WARNING":
        logger.warning(message)
    else:
        logger.error(message)
