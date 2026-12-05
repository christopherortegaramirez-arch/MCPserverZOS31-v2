# MCP z/OS Bridge v2 - Architecture

## Overview

v2 is a clean rewrite of the MCP z/OS bridge. Instead of lifting the v1 code base
as-is, v2 reuses only the components that are still valid, migrating them one by
one from `_ref_v1/` (read-only reference) into the new layered design.

The data flow has a single funnel: every tool response, whatever the domain,
leaves the engine as the same dictionary shape. The MCP layer only serializes it.

## Layers

```text
z/OS (SSH / HTTP)
         ^                |
         | REXX script    | raw text (SSH) / HTTP response
         | (ephemeral)    v
  daemon.py / daemon_http.py           transport, no business logic
         ^                |
         | REXX script    | raw text
         |                v
  engine/racf/     --+ <----> engine/rexx/   render_template(name, **constants)
  modules/jes2/jes2.py --+    REXX template actor: returns script text only
  engine/tws.py    --+        (no I/O, no z/OS access)
  engine/db2_ddf   --+        parse z/OS output and extract data only
                    |
                    v
        +-------------------------+      +-------------------------+
        |   engine/contract.py    |<-----+  code.csv (single)     |
        |   (single funnel)       |      |  code -> hint          |
        +------------+------------+      +-------------------------+
                     |
                     |  always a uniform dict
                     v
                 ZOSEngine
                     |
                     v
        +-------------------------+      +-------------------------+
        |   server.py (FastMCP)   |<-----+  docstrings/*.yaml      |
        |   only serializes JSON  |      |  (loaded at startup)    |
        +------------+------------+      +-------------------------+
                     |
                     |  identical JSON for every tool
                     v
             CLI client --> LLM (AI agent)
```

### Transport: `daemon.py` / `daemon_http.py`

- `daemon.py` manages the persistent SSH connection and returns raw text from z/OS.
- `daemon_http.py` returns the HTTP response when the z/OS side is reached over HTTP.
- Transport code contains no business logic.

### Domain: `engine/`

- `engine/racf/`: RACF domain. Parses RACF output and extracts data only.
- `modules/jes2/jes2.py`: JES2 jobs and spool domain.
- `engine/tws.py`: TWS/OPC domain.
- `engine/db2_ddf`: DB2 DDF domain.

Domain modules return parsed data and error codes. They never build the response
envelope themselves.

### Template actor: `engine/rexx/`

- Renders REXX scripts from templates stored in `engine/rexx/templates/`. Each
  script is `_header.rexx` + `<REXNAME>.rexx` + `_footer.rexx`, concatenated at
  render time.
- Placeholders (`{{NAME}}`) are filled only with constants and strictly validated
  values. The loader never executes, writes or deletes anything.
- Scripts are sent through the daemon, run on z/OS and removed there. No template
  or member is kept on z/OS.
- Diagnostics come back as `MCP_DIAG|code|hex` lines and are parsed by the domain
  module, then mapped to `engine/code.csv` by `contract.py`.

### Funnel: `engine/contract.py`

`contract.py` is the only place where the response envelope is built. Every tool
result, success or failure, passes through it.

Fixed keys, always present:

| Key         | Type    | Description                                                  |
|-------------|---------|--------------------------------------------------------------|
| `module`    | string  | Module that handled the call (for example `racf`, `jes`)     |
| `tool`      | string  | Tool name, always with its module prefix                     |
| `status`    | string  | `ok`, `not_found` or `error`                                 |
| `code`      | string  | Bridge code, resolved against `engine/code.csv`              |
| `zos_code`  | string  | Native z/OS return or reason code, or `null`; never altered  |
| `message`   | string  | Human-readable message                                       |
| `truncated` | boolean | `true` when the data was cut to a size limit                 |
| `data`      | object  | Tool payload, always a dict (empty dict when there is none)  |

Rules:

- Native z/OS error codes are never hidden or rewritten. They go into `zos_code`.
- Error hints are resolved in memory from the single file `engine/code.csv`. Lookup
  cascade: `(module, tool, code)` -> `(module, *, code)` -> `(*, *, code)`.

### Engine facade: `ZOSEngine`

`ZOSEngine` receives the contract dictionaries and hands them to the MCP layer. It
is the single entry point between domains and the server.

### Server: `server.py` (FastMCP)

- Loads the tool docstrings and metadata from `modules/<module>/<module>.yaml` at startup.
- Registers only the tools that match `MCP_MODULES` and `MCP_MAX_RISK` from the
  sectioned `.env` file.
- Only serializes the contract dictionary to JSON. It does not add or change fields.

### Client and AI

The CLI client receives the JSON and passes it to the LLM. Because every tool
returns the same envelope, the agent parses one format for all 64 tools.

## Configuration and metadata

| Source               | Purpose                                                              |
|----------------------|----------------------------------------------------------------------|
| `.env` (sectioned)   | `MCP_MODULES`, `MCP_MAX_RISK`, server and transport settings        |
| `modules/<m>/<m>.yaml` | Tool catalog, parameters, docstrings and risk level (`green`, `amber`, `red`) |
| `engine/code.csv`    | Single source of error code hints                                    |

## Security model

Two layers:

1. **RACF on z/OS** is the authority for permissions. The bridge never simulates
   permissions in Python.
2. **Risk semaphore** (`green` | `amber` | `red`) defined in each tool's YAML
   metadata. `MCP_MAX_RISK` limits which levels are registered.

Hard Python guardrails (for example UID 0, critical userids, groups and HLQs)
are always enforced, whatever the risk level.

Diagnostic tools (for example raw USS command execution) live outside the
contract and are registered only when `MCP_DEV_TOOLS=true`.

## Testing

Every tool must pass a parametrized contract test that validates the envelope
keys, their types and the allowed `status` values.
