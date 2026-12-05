# Tool standard

This document defines how a tool inside a module is named, described, risk-rated,
implemented and tested. It applies to every entry of every `modules/<module>/<module>.yaml`.
Read `DOC/standards/MODULE_STANDARD.md` first.

## Naming

- Mandatory prefix: `<module>_`, for example `jes2_list_jobs`, `racf_describe_user`.
  The loader rejects any other name.
- Lowercase snake_case. The name is the identifier used in YAML, in `server.py`
  `IMPLEMENTATIONS` and in the tests. All three must match exactly.
- Public names, parameters, envelope keys, YAML text and docstrings are in English.

## YAML entry

Every tool is declared in `modules/<module>/<module>.yaml`:

```yaml
module: racf
description: RACF security administration.
rexcode: RAC
tools:
  - name: racf_describe_user
    risk: green
    rexname: RACDU000
    description: Describes a RACF userid using LISTUSER. Read-only.
    when_to_use:
      - Before modifying a userid.
    when_not_to_use:
      - To search several profiles: use racf_search_profiles.
    parameters:
      - name: user_id
        type: string
        required: true
        description: RACF userid, 1 to 8 characters.
      - name: include_omvs
        type: boolean
        required: false
        default: true
        description: Adds the OMVS segment.
    returns: User attributes and connected groups.
    errors:
      not_found: The userid does not exist.
    example: racf_describe_user(user_id="USER01")
```

Keys:

| Key | Required | Rule |
|-----|----------|------|
| `name` | yes | Module prefix, see naming. |
| `risk` | yes | `green`, `amber` or `red`. Drives the risk filter. |
| `rexname` | yes, unless `dev_tool: true` | REXX template name `MMMTTVVV`, see REXX templates. |
| `description` | yes | One or two sentences: what it does and whether it changes state. |
| `parameters` | yes | List, may be empty. Each parameter follows the rules below. |
| `dev_tool` | no | `true` for diagnostic tools. Default `false`. |
| `when_to_use` / `when_not_to_use` | no | Lists of short sentences that guide the agent. |
| `returns` | no | What the payload contains. For dev tools, the plain-text format. |
| `errors` | no | Map of code to meaning. Codes must exist in `engine/code.csv`. |
| `example` | no | One call, with real parameter names. |

Unknown keys fail the loader. Do not add keys without updating the loader and this document.

## Risk levels

| Level | Meaning | Examples |
|-------|---------|----------|
| `green` | Read-only. No state change on z/OS. | Describe a userid, list jobs. |
| `amber` | Changes state that is reversible or limited in scope. | Submit a job, alter a dataset attribute. |
| `red` | Administrative or destructive. Restricted to administrators. | `racf_set_user_omvs`, delete operations. |

`MCP_MAX_RISK` in `.env` decides which levels are registered. The default is `green`:
raise it explicitly to register `amber` or `red` tools.
Dev tools are also hidden unless `MCP_DEV_TOOLS=true`.

## Parameters

- `type`: one of `string`, `integer`, `number`, `boolean`.
- `required: true` means no default in the Python signature. `required: false`
  needs a `default` in YAML that matches the Python default exactly.
- Parameter names in YAML must equal the Python function parameters, in any order.
- Validate and normalize inputs before any z/OS call: DSNs, userids, job names.
  Reject values that could inject commands.
- Overwrite-sensitive operations require an explicit confirmation parameter,
  enforced in code. Example: `racf_set_user_omvs` never overwrites an existing UID
  unless the caller passes that parameter.

## Implementation

A business tool is a plain Python function decorated with `@contract`:

```python
from daemon import daemon
from engine.contract import contract, fail, not_found, ok

@contract("racf", "racf_describe_user")
def describe_user(user_id: str, include_omvs: bool = True):
    try:
        rc, stdout, stderr = daemon.execute(f"LISTUSER {user_id}")
    except ConnectionError as exc:
        return fail("SSH_ERROR", str(exc))
    if "USER NOT FOUND" in stdout:
        return not_found("NOT_FOUND", f"Userid {user_id} does not exist.")
    return ok({"user_id": user_id, "raw": stdout})
```

Rules:

- Return only `ok(...)`, `not_found(...)` or `fail(...)` from `engine/contract.py`.
  Never return a dict built by hand.
- `data` is always a dict. Use an empty dict when there is no payload.
- Put native z/OS codes in `zos_code`, unchanged. Put bridge codes in `code`,
  which must exist in `engine/code.csv`.
- When a REXX exec exits with `rc != 0` and emits no MCP error, return
  `fail("INTERNAL_ERROR", message=<stdout + stderr, stripped and bounded>, zos_code=<native code or None>)`.
  Find the native code with `engine/rexx/output.py:find_native_code`, searching only the `MCP_MSG`
  texts and `stderr`, never data rows (job names such as `PAYR0001` match the pattern).
  The RC is not kept in the envelope.
- Handle expected failures inside the tool with `ok`, `not_found` or `fail`. The
  `@contract` decorator only maps unexpected exceptions.
- The tool stays a thin wrapper: parsing lives in the module, transport in `daemon.py`.

### Dev tools (exception, not a model)

A `dev_tool: true` entry is a diagnostic exception. It stays outside the contract,
returns plain text and is registered only when `MCP_DEV_TOOLS=true`. The envelope
harness skips it.

Dev tools do not meet this standard and must never be used as a template for a
business tool. Do not copy their output format, their lack of `@contract` or their
missing error codes into a business module. A dev tool that is not `dev_tool: true`
is not allowed.

## Envelope

Every business tool returns exactly these keys, built only by `engine/contract.py`:

`module`, `tool`, `status` (`ok` | `not_found` | `error`), `code`, `zos_code`,
`message`, `truncated`, `data`.

Set `truncated: true` when the data is cut to a size limit. The server only
serializes the dict; it never adds or changes fields.

## Error codes

- Add every code a tool returns to `engine/code.csv` with its `module`, `tool`,
  `code`, `description` and `hint`.
- Lookup cascade: `(module, tool, code)`, then `(module, *, code)`, then `(*, *, code)`.
- Declare the same codes in the YAML `errors` block so the agent knows them.
- Message codes raised by the REXX template use `<PREF><SEVERITY><NN>` (for example
  `RACDUE01`), where `PREF` is the first five characters of `rexname`, `SEVERITY` is
  `I`, `W` or `E`, and `NN` is two digits. Each one is a row in `engine/code.csv`.

## REXX templates

- Every business tool has a `rexname` in its YAML entry, whether or not it runs REXX.
  `dev_tool: true` entries may omit it.
- `rexname` is 8 characters `MMMTTVVV`, validated with `^[A-Z]{5}[0-9]{3}$`:
  - `MMM`: the module `rexcode`.
  - `TT`: two uppercase letters that identify the tool inside the module (`DU` for
    `racf_describe_user`). Unique within the module.
  - `VVV`: three-digit body version (`000`). Older versions are kept for rollback.
- The body lives in `engine/rexx/templates/<rexname>.rexx`. The shared header and
  footer are `_header.rexx` and `_footer.rexx` in the same folder.
- The body calls `call finish` on every path and does not define `signal on` or the
  footer routines.

## Tests

- Every YAML tool is exercised by the parametrized contract harness
  (`CatalogContractHarness` in `tests/test_contract.py`) with sample arguments.
  It checks identity, status and the `data` dict.
- Add tool-specific unit tests only for behaviour the tool introduces: the
  guardrails, the `not_found` path, the truncation flag, the risk filter.
- Do not write tests that only restate the YAML or check constants.
- Run the suite with filtered output:
  `python3 -m unittest discover -s tests -t . 2>&1 | grep -E "^(FAIL|ERROR|Ran|OK)"`

## Tool checklist

1. Name has the `<module>_` prefix and matches the Python function and `IMPLEMENTATIONS` key.
2. `risk` is correct for what the tool does on z/OS.
3. YAML parameters match the Python signature, including `required` and `default`.
4. Inputs are validated before any z/OS call.
5. Returns only through `ok`, `not_found` or `fail`, with `data` as a dict.
6. Every error code exists in `engine/code.csv` and in the YAML `errors` block.
7. For business tools, `rexname` is set, matches `MMMTTVVV`, starts with the module `rexcode`, and its body exists in `engine/rexx/templates/`. Dev tools are exempt.
8. An `example` uses real parameter names.
9. The contract harness passes. The tool is checked against z/OS when it touches the mainframe.
