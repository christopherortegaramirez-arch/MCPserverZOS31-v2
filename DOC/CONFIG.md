# Configuration (`config.py`)

## Source

All settings come from a single sectioned file, `.env`, at the repository root.
Environment variables set in the operating system take precedence over `.env`.

`.env` is git-ignored. Do not commit it. Use it for local values only.

Settings are typed and validated with Pydantic Settings. If a required value is
missing or invalid, the import of `config.py` fails and the server does not start.

## Variables

### `[Z/OS CONNECTION]`

| Variable                 | Required | Default | Description                                                        |
|--------------------------|----------|---------|--------------------------------------------------------------------|
| `TARGET_IP`              | yes      | none    | IP address or DNS name of z/OS (USS)                               |
| `SSH_PORT`               | no       | `22`    | SSH port, 1 to 65535                                               |
| `SSH_USER`               | yes      | none    | RACF service user with an OMVS segment                             |
| `SSH_KEY_PATH`           | yes      | none    | Private key: OpenSSH (RSA, Ed25519, ECDSA) or unencrypted PuTTY `.ppk` |
| `SSH_TIMEOUT`            | no       | `60`    | Socket timeout and default command timeout, in seconds             |
| `SSH_BANNER_TIMEOUT`     | no       | `60`    | Timeout for the SSH banner exchange (z/OS reverse DNS can be slow) |
| `SSH_KEEPALIVE_INTERVAL` | no       | `30`    | Transport keep-alive interval, in seconds                          |
| `SSH_MAX_RETRIES`        | no       | `10`    | Reconnection attempts before raising `ConnectionError`             |
| `SSH_RETRY_DELAY`        | no       | `3`     | Pause between reconnection attempts, in seconds                    |

### `[MCP SERVER]`

| Variable         | Required | Default | Description                                                                 |
|------------------|----------|---------|-----------------------------------------------------------------------------|
| `MCP_MODULES`    | no       | empty   | Modules to register, comma-separated (for example `jes,ds`)                 |
| `MCP_MAX_RISK`   | no       | `green` | Risk ceiling: `green`, `amber` or `red`                                     |
| `MCP_DEV_TOOLS`  | no       | `false` | Registers diagnostic tools outside the contract                             |

### `[AUDIT AND LOG]`

| Variable          | Required | Default               | Description                                                        |
|-------------------|----------|-----------------------|--------------------------------------------------------------------|
| `AUDIT_LOG_PATH`  | no       | `mcp_zos_audit.log`   | Base name of the audit file. Relative paths are stored under `logs/` |
| `LOG_LEVEL`       | no       | `INFO`                | One of `DEBUG`, `INFO`, `WARNING`, `ERROR`                         |

### `[CONTRACT]`

| Variable           | Required | Default | Description                                                      |
|--------------------|----------|---------|------------------------------------------------------------------|
| `MCP_MAX_CHARS`    | no       | `100000`| Maximum characters of envelope `data` returned inline. Larger data is written to a JSON file in `MCP_STAGING_DIR` and the envelope returns `truncated: true` with `data.file` and `data.fields` |
| `MCP_STAGING_DIR`  | no       | `tmp`   | Directory for staged envelope data, named `<tool>_YYMMDD_HHMMSS.json`. Relative paths are resolved from the repository root |

### `[ZERO FOOTPRINT]`

| Variable       | Required | Default | Description                                                                                       |
|----------------|----------|---------|---------------------------------------------------------------------------------------------------|
| `USS_TMP_DIR`  | yes      | none    | Working directory on z/OS USS for ephemeral REXX scripts, for example `/u/<userid>/tmp`. Created on first use (`mkdir -p -m 700`). Each script is deleted after execution; the directory stays.     |

## Path resolution

- A relative `SSH_KEY_PATH` is resolved from the repository root.
- A relative `AUDIT_LOG_PATH` is stored under `logs/`.
- Absolute paths are used as they are.

## Example

```text
# [Z/OS CONNECTION]
TARGET_IP=192.168.100.2
SSH_USER=MCPSERV
SSH_KEY_PATH=/home/user/keys/rsa_ppk_w_mcpserv.ppk
```

## Guardrails are not configurable

Hard Python guardrails (for example UID 0, critical userids, critical groups and
HLQs) are constants in code. They are not environment settings, so they cannot be
disabled from `.env`.
