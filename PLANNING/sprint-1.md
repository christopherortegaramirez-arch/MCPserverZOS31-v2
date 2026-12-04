# Sprint 1 - Backbone and JES2 pilot

## Phase 1: Backbone (transversal skeleton)

Before migrating any business module, build the four blocks that every module shares.

### 1.1 Base and transport (`config.py`, `audit.py`, `daemon.py`)

Status: done, except the items marked pending.

- `config.py`: done. Reads the single sectioned `.env`; `MCP_MAX_RISK` defaults to `red`; `USS_TMP_DIR` defaults to `/tmp`. Per-module limits: pending, added with each module.
- `audit.py`: done. Explicit `init_audit()` (no import side effects), central secret masking, one log file per startup. Correlation IDs: deferred until concurrency requires them.
- `daemon.py`: done. Shared transport with keep-alive, bounded reconnection (`ensure_connected`), concurrent stdout/stderr draining, `warm_up()` for the startup prewarm.
- `requirements.txt`: done.
- The daemon has already been validated against z/OS with `uname -a`.

### 1.2 The funnel (`engine/contract.py` + `engine/code.csv`)

Status: done. Documented in `DOC/CONTRACT.md`.

- Done: single envelope constructor (8 fixed keys, type-validated), `ok`/`not_found`/`fail` constructors, `@contract` decorator (maps `ValueError`, `ConnectionError` and generic exceptions), fail-fast loader for `engine/code.csv`, cascade lookup, `IKJ56500I` entry, 9 unit tests in `tests/test_contract.py` passing.
- Done: unhandled-error tracebacks are masked with secrets registered via `audit.register_secret()`.
- `zos_code` is a single string, or `null` when there is no native z/OS code.


### 1.3 YAML loader and risk semaphore (`docstrings/`, `server.py`)

Status: done. Documented in `DOC/DOCSTRINGS.md`.

- Done: loader in `docstrings/loader.py` reads one English YAML per active module and fails fast on missing keys, unknown keys, invalid risk, wrong module prefix, or any mismatch with the Python signature.
- Done: `server.py` registers only the tools that pass `MCP_MODULES`, `MCP_MAX_RISK` and `MCP_DEV_TOOLS` (`dev_tool: true` entries).
- Done: 7 unit tests in `tests/test_catalog.py`. The catalog is empty until the first module migrates.

### 1.4 Contract test (`tests/test_contract.py`)

Status: done. The envelope unit tests and the parametrized harness (`CatalogContractHarness`) check each declared tool with sample arguments; it runs automatically for every module that migrates.

- Set up from day one so that every migrated tool is automatically checked against the envelope contract.

### 1.5 Diagnostic tool `modules/uss/` (after server)

Status: done, pending the z/OS validation below.

- Module `uss` in its own folder: `modules/uss/uss.py` (implementation) and `modules/uss/uss.yaml` (catalog). Tool: `uss_run_command`, risk `red`, `dev_tool: true`.
- Ported from `_ref_v1/engine/uss.py`, adapted to `daemon.execute`. Auditing is done by the daemon; the v1 duplicate audit calls are dropped.
- It stays outside the contract (rule 9) and returns plain text (`RC=<n>` line, then stdout and an optional stderr section).
- Registered only when `MCP_DEV_TOOLS=true`. The envelope harness skips `dev_tool` entries.
- Validate with the same `uname -a` check against z/OS.

### 1.6 Module and tool standards

Status: done. Documented in `DOC/standards/MODULE_STANDARD.md` and `DOC/standards/TOOL_STANDARD.md`, and referenced from `.github/copilot-instructions.md`.

- Every new module and tool follows these two documents: folder layout, lifecycle, naming, YAML entry, risk levels, envelope and tests.
- Fixed envelope built only by `engine/contract.py`; tool-specific content goes only in `data`.
- Stateless: no approval tokens and no approval gate in the bridge. The brake on z/OS is the technical RACF user.

## Phase 2: Tracer bullet - JES2 first

Status: in progress. `jes2_list_jobs` done (body `JESLJ003`, 53 unit tests OK, live-checked on VS01); `jes2_read_job_output` is next. Analysis and tool list in `PLANNING/jes2_migration_v1_to_v2.md`. Open topics in `PLANNING/jes2_temas_pendientes.md`.

Once the skeleton runs, JES2 is the best module to exercise v2 end to end, not RACF or Db2:

- **Right size:** much smaller than RACF (28 tools), so it works against z/OS the same day.
- **Exercises the whole diagram:** uses `daemon.py` plus real ephemeral REXX. It covers the three envelope states (`ok`, `not_found` for a non-existent job, and `error`), the `truncated` flag with large spool output, and the real risk filter: starting with `MCP_MAX_RISK=green` makes `jes2_submit_job` disappear from the catalog, and raising it to `amber` brings it back.
- **Highest payoff:** v1 JES2 built dictionaries by hand and held submission tokens. Porting it to stateless validates that the new design holds up against the real mainframe.

## Phase 3: Cascade

Once JES2 runs cleanly with Copilot CLI connected to the v2 MCP:

1. **Datasets:** reuse `helpers.py` and the same REXX pattern as JES2.
2. **RACF:** the largest module, but with `prepare_*` / `confirm_*` removed and already well organized in v1, it should migrate quickly.
3. **TWS/OPC.**
4. **Db2 DDF:** transplant `daemon_http.py` and verify that the HTTP path goes through the same `contract.py` without changes.
5. **System Automation / NetView:** built from scratch on the clean base.

## Pending items carried over

- Per-module limits in `config.py`, added with each module.
- Permissions of the public key file (775, not secret) and the `known_hosts` decision (from the bitacora).
