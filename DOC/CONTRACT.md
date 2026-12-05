# Contract funnel (`engine/contract.py`)

Status: implemented. Tests in `tests/test_contract.py`.

## Purpose

Every MCP tool result, success or failure, goes through `engine/contract.py`. It builds
the single JSON envelope that clients parse, so every tool returns the same shape.

## Envelope

The envelope always has exactly these 8 keys, in this order:

| Key         | Type    | Rule                                                              |
|-------------|---------|-------------------------------------------------------------------|
| `module`    | string  | Non-empty. For example `racf`, `jes`, `ds`, `db2`, `tws`.         |
| `tool`      | string  | Non-empty, with its module prefix (for example `racf_describe_user`). |
| `status`    | string  | One of `ok`, `not_found`, `error`.                                |
| `code`      | string  | Non-empty. `OK` on success, never `null`.                         |
| `zos_code`  | string or null | Native z/OS code (for example `ICH408I`), or `null`. Never altered. |
| `message`   | string  | Human-readable text. Empty string when there is nothing to add. On `ok`, it carries informational text (for example `TODO OK`). |
| `truncated` | boolean | `true` when `data` was cut to a size limit or staged to a file. Status stays `ok`.    |
| `data`      | object  | Always a dict. `{}` when there is no payload. Holds `warnings` (list of `{code, message}`) when the REXX body emitted warnings. |

## Staging large data

When the serialized `data` exceeds `MCP_MAX_CHARS` (see `CONFIG.md`), `engine/contract.py`
writes the full data to `MCP_STAGING_DIR` as `<tool>_YYMMDD_HHMMSS.json` and returns:

- `truncated: true`, `status` unchanged.
- `data.file`: path of the staged file.
- `data.format`: always `json`.
- `data.fields`: top-level keys that were moved to the file.

Scalars stay inline in `data`; lists and dicts go to the file.

## Building results

Tools return a `ContractResult` built by one of three constructors:

- `ok(data=None, code="OK", message="", truncated=False, zos_code=None, warnings=None)`
- `not_found(code="NOT_FOUND", message="", zos_code=None, data=None)`
- `fail(code="INTERNAL_ERROR", message="", zos_code=None, data=None)`

`fail` sets `status: "error"`. The decorator `@contract(module, tool)` converts the
result into the envelope.

Warnings never change `status`. `build_envelope` copies them into `data["warnings"]`
and leaves the caller's `data` untouched. A caller `data` that already has a `warnings`
key is rejected.

REXX output (`engine/rexx/output.py`) maps message levels: `E` is an error, `W` a warning
(`data.warnings`) and `I` an informational message (`message`).

## Error catalog (`engine/code.csv`)

Columns: `module,tool,code,description,hint`. The key is `(module, tool, code)`, and
`*` is a wildcard. The file is loaded once at import time. The loader fails fast when the
file is missing, a column is missing or a key is duplicated.

Lookup cascade: `(module, tool, code)` -> `(module, *, code)` -> `(*, *, code)`.

The same cascade is used for `zos_code` and `code`. Hints from `not_found` and `error`
results are appended to `message`, without duplicates. Hints are never added to `ok`
results.

If a native z/OS code is not in the catalog, it is kept as-is in `zos_code` and the raw
message from the module is preserved.

## Decorator behavior

`@contract(module, tool)` maps exceptions raised by a tool:

| Exception         | Result                              |
|-------------------|-------------------------------------|
| `ValueError`      | `status: error`, `INVALID_INPUT`    |
| `ConnectionError` | `status: error`, `SSH_ERROR`        |
| any other         | `status: error`, `INTERNAL_ERROR`, traceback logged to the audit logger |

A tool may also return an already-built envelope; it is returned unchanged.

## Known gaps

- Traceback logging does not mask secrets yet. Masking will be added once the
  decorator is wired to `config` and `audit` in the server layer.
