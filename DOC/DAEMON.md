# SSH Daemon (`daemon.py`)

## Role

`daemon.py` owns the persistent SSH transport to z/OS UNIX System Services. It is
transport only: it returns raw stdout, stderr and the return code, and contains no
business logic. Domain modules and the contract funnel sit above it.

## Lifecycle

The daemon is a singleton object (`daemon`) inside the MCP server process. It is
not a separate service.

- The server is expected to call `daemon.warm_up()` at startup, in a background
  thread, so the first tool call does not pay the connection cost.
- Every command calls `ensure_connected()` first. If the transport is down, it
  reconnects automatically.
- The server is expected to call `daemon.close()` on shutdown.

## Keys

`load_private_key()` accepts:

- OpenSSH private keys: RSA, Ed25519 and ECDSA.
- PuTTY `.ppk` keys (v2 and v3 format), RSA and unencrypted only.

Passphrase-protected `.ppk` keys are rejected with a clear error. The key is
parsed once and cached in memory.

## Connection

`connect()` opens the TCP socket with `SSH_TIMEOUT`, sets the banner timeout to
`SSH_BANNER_TIMEOUT`, authenticates, and enables keep-alive every
`SSH_KEEPALIVE_INTERVAL` seconds. If authentication fails, the socket is closed
and the failure is audited.

## Reconnection

`ensure_connected()` retries up to `SSH_MAX_RETRIES` times with `SSH_RETRY_DELAY`
seconds between attempts. If every attempt fails, it audits
`SSH_RETRIES_EXHAUSTED` with status `CRITICAL` and raises `ConnectionError`. The
contract layer (not built yet) is expected to map that error to an `SSH_ERROR`
envelope.

## Command execution

`execute(command, timeout=None, secrets=())` returns `(rc, stdout, stderr)`.

- stdout and stderr are read concurrently until the command exits. Reading them
  one after the other can stall the remote process when one window fills.
- If the command does not finish within the timeout (default `SSH_TIMEOUT`), the
  channel is closed and the call raises `TimeoutError`.
- Every value in `secrets` is replaced by `********` in the audit trail. The
  values are not altered in the command actually sent, nor in the returned output.
  Callers must pass every secret that appears in the command.

## Audit events

| Action                  | Status                        | When                                         |
|-------------------------|-------------------------------|----------------------------------------------|
| `SSH_CONNECT`           | `SUCCESS` or `FAILED`         | Each connection attempt                      |
| `SSH_RETRIES_EXHAUSTED` | `CRITICAL`                    | All reconnection attempts failed             |
| `EXEC_COMMAND`          | `SUCCESS`, `RC_<n>` or `FAILED` | Each command, with its return code          |
| `SSH_DISCONNECT`        | `SUCCESS`                     | Graceful shutdown                            |

Output bytes and duration are recorded. The output itself is not written to the
audit trail.

## Validation

Validated against a real z/OS host with `uname -a` (`OS/390 VS01 29.00`), including
automatic reconnection, secret masking and clean shutdown.
