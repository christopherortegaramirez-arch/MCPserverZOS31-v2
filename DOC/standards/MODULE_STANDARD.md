# Module standard

This document defines what a module is in MCP z/OS Bridge v2 and how it is
structured, registered and validated. Read it before creating a new module.
The tool-level rules live in `DOC/standards/TOOL_STANDARD.md`.

## What a module is

A module is a business domain of z/OS (for example `jes`, `racf`, `ds`, `db2`,
`tws`). It groups related tools under one name, one folder and one YAML catalog.
Modules are the unit of activation: only the modules listed in `MCP_MODULES`
are loaded.

## Folder layout

One folder per module under `modules/`:

```text
modules/<module>/
    __init__.py        empty, marks the package
    <module>.py        implementation: one Python function per tool
    <module>.yaml      catalog: source of truth for the agent and the risk level
```

Rules:

- The module name is lowercase: letters, digits and underscores, starting with a
  letter (`^[a-z][a-z0-9_]*$`). It is the prefix of every tool name.
- The module declares its `transport`: `rexx` (default), `ddf` (Db2 REST API) or `ssh`
  (USS shell, `dev_tool` entries only). With `rexx`, it also declares a `rexcode`: three
  uppercase letters (`RAC` for `racf`), unique across modules. It is the first three
  characters of every `rexname` of the module.
- Every module is created inside `modules/` at the project root (`modules/<module>/`).
  Never place a module implementation in `engine/` or at the root.
- The folder name, the file names and the `module:` key in the YAML must match.
- Helpers shared by several modules live in `engine/`, not in another module's
  folder. Domain parsing lives in the module; transport lives in `daemon.py`.
- `_ref_v1/` is READ-ONLY. Read only the specific file being migrated; never
  edit it and never scan it recursively.

## Layers

A module sits between the transport and the funnel:

```text
server.py -> modules/<module>/<module>.py -> daemon.py -> z/OS
                        |
                        v
              engine/contract.py (envelope)
```

- Use `daemon.execute` (or the daemon API) for every z/OS call. Do not open SSH
  or HTTP connections from a module.
- Business tools return the envelope through `@contract(module, tool)` from
  `engine/contract.py`. Only `dev_tool` entries may return plain text.
- The module parses z/OS output and returns data. It never builds the envelope by
  hand and never invents fields.
- Native z/OS codes are never rewritten; they travel in `zos_code`.

## Module lifecycle

Adding a module is a sequence of steps. The server does not start if the catalog
and the registration are inconsistent, but the steps below cover everything the
loader cannot check.

### 1. Design

- Name the module (lowercase, one word where possible) and list its tools with
  their risk level before writing code.
- Confirm that its dependencies (daemon, contract, engine helpers) already exist.
- Do not model a new module on a dev tool. Use the first business module migrated
  as reference, once it exists and passes review.

### 2. Files

- Create `modules/<module>/` with `__init__.py` (empty), `<module>.py` and
  `<module>.yaml`.
- Start `<module>.py` with a banner docstring that states the responsibility, in
  the same style as the existing files (`server.py`, `docstrings/loader.py`):

  ```python
  """
  ================================================================================
  MCP z/OS BRIDGE v2 - MODULES/<MODULE>/<MODULE>.PY
  ================================================================================
  Responsibility: <one line>.
  ================================================================================
  """
  ```

- Keep one responsibility per file. Parsing of z/OS output stays in the module;
  shared helpers move to `engine/` once a second module needs them.
- Modules never import from another module's folder. Shared behaviour goes to `engine/`.

### 3. Configuration

- Per-module limits (for example maximum rows or maximum output size) are declared
  in `config.py` when the module is added. Read them from `.env`, never hard-code them
  in the module. This closes the sprint pending item "Per-module limits".
- Add every new setting to `.env` in its module section and to `DOC/CONFIG.md`.
- Add the module name to `MCP_MODULES` in `.env` (for example `MCP_MODULES=uss,jes`).
  `.env` is gitignored and holds secrets: never commit it.
- Choose `MCP_MAX_RISK` for the test run. Use `green` first to confirm that amber
  and red tools disappear from the catalog, then raise it.

### 4. Catalog and implementation

- Describe every tool in `<module>.yaml` following `DOC/standards/TOOL_STANDARD.md`.
- Implement each tool as a plain Python function. Its parameters must match the
  YAML parameters exactly (names, `required`, `default`).
- Register each implementation in `IMPLEMENTATIONS` in `server.py`, keyed by module
  name and then by the full tool name:

  ```python
  from modules.<module>.<module> import <function> as <tool_name>

  IMPLEMENTATIONS = {
      "<module>": {"<tool_name>": <tool_name>},
  }
  ```

- Every YAML tool needs an implementation and every implementation needs a YAML
  entry. The loader fails at startup otherwise.

### 5. Error codes and envelope

- Add every code a tool can return to `engine/code.csv`, keyed by
  `(module, tool, code)`, with `*` as wildcard where the hint is shared.
- Return only through `ok`, `not_found` and `fail` (see the tool standard).

### 6. Tests

- The contract harness runs automatically for every YAML tool with sample arguments.
  Run it after every change to the catalog.
- Add the module's own unit tests in `tests/` only for behaviour the module
  introduces: guardrails, `not_found` paths, truncation, parsing of z/OS output.
  Mock `daemon.execute`; do not require the mainframe for unit tests.
- Add no tests that restate the YAML, check constants or test language features.
- Run the suite with filtered output:
  `python3 -m unittest discover -s tests -t . 2>&1 | grep -E "^(FAIL|ERROR|Ran|OK)"`

### 7. Startup check

- Start the server with the real `.env` and confirm the registered tools in the
  startup log (`Registered N tools`).
- Check the risk filter: with `MCP_MAX_RISK=green`, amber and red tools must not
  appear; raising the level must bring them back.
- Confirm that `stdout` carries only the MCP transport: no `print()` output.

### 8. Mainframe validation

- When a module is complete, run a battery of live tests on VS01 with connection
  users of different privileges (for example, a user without RACF authority, a user
  with SDSF access and an administrator). Its purpose is to find behaviour the unit
  tests cannot see.
- Start the battery with read-only tools. Never run `amber` or `red` tools against
  the mainframe without an explicit decision from Cristofor and a safe target.
- Error paths (`not_found`, invalid input, dropped connection) are covered by unit
  tests where the tool introduces them. They do not need a per-path live record.
- Record in the closing entry of `PLANNING/bitacora.md` only the findings that change
  the code or the standards.

### 9. Documentation

- Update every document that lists modules or tools:
  - `DOC/DOCSTRINGS.md` when the catalog format or loader rules change.
  - `DOC/CONFIG.md` for every new `.env` key.
  - `DOC/DOCS_ARCHITECTURE.md` when a layer, folder or security rule changes.
  - `DOC/CONTRACT.md` when a code or envelope rule changes.
- Keep documentation in English.

### 10. Closing

- Add a dated line to `PLANNING/bitacora.md`, in English, with the commit hash.
- Commit in English with the Co-authored-by trailer, and push only when Cristofor asks.

## Startup validation

`docstrings/loader.py` fails fast (`CatalogError`) when:

- the YAML file is missing or is not valid YAML;
- the `module:` key does not match the folder name;
- a required key is missing or an unknown key is present;
- a tool has no implementation, or an implementation has no YAML entry;
- YAML parameters differ from the Python signature (names, required flag, default).

## Guardrails

- Hard Python guardrails (UID 0, critical userids, critical groups, critical HLQs)
  are enforced in the module code, whatever the risk level.
- Validate and normalize every DSN before building any USS or TSO command.
- RACF is the authority for permissions. Translate its diagnostics; never simulate
  permissions in Python.
- Stateless execution: do not add `prepare_*` or `confirm_*` tools, approval tokens,
  TTLs or in-memory approval stores. The server keeps no state between calls.
- No approval gate exists in the bridge. Whoever invokes a tool (the operator in the
  CLI, or an orchestrator such as ServiceNow or Helix) is responsible for the action.
  The bridge does not ask for a second approval and does not call ServiceNow.
- The brake on z/OS is the technical RACF user (for example `MCPSERV`). If that user
  lacks authority, the tool fails with `NOT_AUTHORIZED`; the bridge never works around it.
- The only confirmation allowed is an explicit parameter on an overwrite-sensitive
  tool (see `TOOL_STANDARD.md`), enforced in code. It is not an approval step.
- RACF passwords are never written to logs, documentation, commits or audit trails.

## Z/OS footprint

- REXX scripts, JCL and staging files are defined by the Python code, created
  atomically during the operation and deleted immediately afterwards, even on
  errors when possible.
- Never create or require PDS members, USS files or support datasets as a
  prerequisite. The bridge deploys with Python code and SSH access only.
- Read and write MVS content with ephemeral REXX (`bpxwdyn`, `EXECIO DISKR` and
  `DISKW`) so that column 1 and the FB, VB, FBA and VBA formats are preserved.

## Output rules

- `stdout` belongs to the MCP JSON-RPC transport. Never `print()` in a module.
  Logs go to `stderr` and the audit file through `audit.py`.
- Keep output bounded. When a result is cut to a size limit, set `truncated: true`.
