# Sprint 1 - Backbone and JES2 pilot

## Phase 1: Backbone (transversal skeleton)

Before migrating any business module, build the four blocks that every module shares.

### 1.1 Base and transport (`config.py`, `audit.py`, `daemon.py`)

Status: done, except the items marked pending.

- `config.py`: done. Reads the single sectioned `.env`; `MCP_MAX_RISK` defaults to `red`; `USS_TMP_DIR` defaults to `/tmp`. Per-module limits: pending, added with each module.
- `audit.py`: done. Explicit `init_audit()` (no import side effects), central secret masking, one log file per startup. Correlation IDs: deferred until concurrency requires them.
- `daemon.py`: done. Shared transport with keep-alive, bounded reconnection (`ensure_connected`), concurrent stdout/stderr draining, `warm_up()` for the startup prewarm.
- `requirements.txt`: done.
- Pending: plug `uss.py` behind `MCP_DEV_TOOLS=true`, only to confirm that SSH against the Hercules host responds. The daemon has already been validated against z/OS with `uname -a`.

### 1.2 The funnel (`engine/contract.py` + `errors.csv`)

- Single envelope constructor: `module`, `tool`, `status`, `code`, `zos_code`, `message`, `truncated`, `data`.
- Decorator that injects `module` and `tool`, and catches `ConnectionError` raised by the daemon.
- In-memory loader for the unified `errors.csv`.

### 1.3 YAML loader and risk semaphore (`docstrings/`, `server.py`)

- Loader that reads the English YAML files at startup. It fails fast if a key or a risk level is missing.
- Filter in `server.py` that registers in FastMCP only the tools that pass `MCP_MODULES` and `MCP_MAX_RISK`.

### 1.4 Contract test (`tests/test_contract.py`)

- Set up from day one so that every migrated tool is automatically checked against the envelope contract.

## Phase 2: Tracer bullet - JES2 first

Once the skeleton runs, JES2 is the best module to exercise v2 end to end, not RACF or Db2:

- **Right size:** much smaller than RACF (28 tools), so it works against z/OS the same day.
- **Exercises the whole diagram:** uses `daemon.py` plus real ephemeral REXX. It covers the three envelope states (`ok`, `not_found` for a non-existent job, and `error`), the `truncated` flag with large spool output, and the real risk filter: starting with `MCP_MAX_RISK=green` makes `jes_submit_job` disappear from the catalog, and raising it to `amber` brings it back.
- **Highest payoff:** v1 JES2 built dictionaries by hand and held submission tokens. Porting it to stateless validates that the new design holds up against the real mainframe.

## Phase 3: Cascade

Once JES2 runs cleanly with Copilot CLI connected to the v2 MCP:

1. **Datasets:** reuse `helpers.py` and the same REXX pattern as JES2.
2. **RACF:** the largest module, but with `prepare_*` / `confirm_*` removed and already well organized in v1, it should migrate quickly.
3. **TWS/OPC.**
4. **Db2 DDF:** transplant `daemon_http.py` and verify that the HTTP path goes through the same `contract.py` without changes.
5. **System Automation / NetView:** built from scratch on the clean base.
