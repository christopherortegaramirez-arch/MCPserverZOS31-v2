# Audit Trail (`audit.py`)

## Role

`audit.py` formats and writes the audit trail. It does not decide what to audit:
the caller does. The SSH daemon audits transport events, and the tool layer audits
operations.

## Rules

- Nothing is written to stdout. FastMCP uses stdout for the JSON-RPC transport, so
  any stray output corrupts the protocol.
- Output goes to two destinations: one rotating file and stderr.
- Nothing is configured on import. Importing the module creates no files.

## Initialization

`init_audit()` attaches the handlers once. The server is expected to call it at
startup. `audit_event()` also calls it on first use, so calling it explicitly is
optional.

Calling `init_audit()` again has no effect.

## Files

- Path: `AUDIT_LOG_PATH`, stored under `logs/` when relative.
- One file per startup, with the start time in its name. For example,
  `logs/mcp_zos_audit_20261203_191103.log`.
- Each file rotates at 10 MB and keeps 5 backups.
- Old startup files are not deleted automatically.

## Line format

```text
2026-12-03 19:11:04 [INFO] [mcp_zos_audit] [AUDIT] ACTION=EXEC_COMMAND USER=MCPSERV STATUS=SUCCESS RC=0 CMD="uname -a" DETAILS=Duration: 1.103s | stdout bytes: 26
```

Fields:

- `ACTION`: event name, such as `EXEC_COMMAND` or `SSH_CONNECT`.
- `USER`: the SSH user the bridge runs as.
- `STATUS`: `SUCCESS`, `OK`, `WARNING`, `FAILED`, `CRITICAL`, or `RC_<n>` for a
  non-zero return code.
- `RC`: return code, when the event has one.
- `CMD`: command, when the event has one. Quoted.
- `DETAILS`: free text.

Lines without the `[AUDIT]` prefix are operational log messages from the same
logger. They share the file and make no audit claim.

## Levels

| Status                 | Level     |
|------------------------|-----------|
| `SUCCESS`, `OK`        | `INFO`    |
| `WARNING`              | `WARNING` |
| anything else          | `ERROR`   |

## Secret masking

`audit_event(..., secrets=[...])` replaces every value in `secrets` with
`********` in `CMD` and `DETAILS`. Masking happens in `audit.py`, before any handler
receives the text. Callers pass the secrets they know about. Masking covers only
the values passed in.

## Not included yet

- Correlation IDs. They will be added when concurrent tool calls make the trail
  ambiguous.
- Retention policy for old startup files.
- Integrity checks (hash chaining). The file is plain text.
