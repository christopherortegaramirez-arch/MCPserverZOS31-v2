# Bitácora (histórico)

Entries moved from `PLANNING/BITACORA.md` to keep the active log short. Newest first is not required; order is chronological.

## 2026-12-04

- Reviewed `PLANNING/rexx_template_actor.md` (REXX template actor design). No code run.
- Closed design decisions:
  - Location in `engine/rexx/` (shared helper, per `MODULE_STANDARD.md`).
  - Composition: `_header.rexx` + `<REXNAME>.rexx` + `_footer.rexx`, concatenated at render.
  - `rexname` = `MMMTTVVV` (8 chars): 3-letter module, 2-letter tool, 3-digit body version.
  - `pref = substr(rexname,1,5)` identifies the tool; message code `<PREF><SEVERITY><NN>`.
  - Runtime values are validated in Python and substituted; `parse arg` is not used for values.
  - `addMcpMsg` takes (code, text); `finish` emits one `MCP_DIAG|code|hex` line per message.
    The RC of host commands stays in `mRc`; no `rcode` in the protocol.
  - `PROFILE MSGID` is in the common header. `address TSO` is not yet in the skeleton.
  - `ISFCALLS` is a v1 example only, kept for comparison trials.
- Added a reference `select` body example (not final).
- Fixed inconsistencies found in review (header wording, LU example, tail names).
- Open: two-digit `NN` scheme, protocol keyword confirmation, common handler codes,
  LU return-code mapping in `engine/code.csv`, packaging of `.rexx` templates,
  `address TSO`, `PROFILE MSGID` on non-RACF modules.
- Next: implement the Python loader in `engine/rexx/` (render, validation, unit tests),
  then run the skeleton end to end on VS01.
- JES2 `jes2_list_jobs` session (afternoon):
  - Added dev tool `uss_run_rexx_template` (`modules/uss/`): renders header + template + footer,
    uploads to a temporary USS file (heredoc), runs and removes it. Tests pass (34).
  - `JESLJ000` kept as v1 reference. `JESLJ001` is v2: `JCLASS`/`SYSNAME` instead of
    `CLASS`/`SYSPLEX`, `isfcols` removed, `emitted >= max_rows` end condition.
  - `JESDG000` is a diagnostic body that lists SDSF stems per queue (ST, DA, O).
  - Open: `STATUS`/`RETCODE`/`JCLASS` blank in sampled rows; `SYSNAME` is the system, not the sysplex.
  - Summary saved in `PLANNING/jes2_session_summary.md`; feedback for architecture in `PLANNING/feedback_jes2.md`.
  - Next session: start the Python `jes2.py` implementation of `jes2_list_jobs`: placeholder
    validation, `limit + 1` with trim and `truncated`, and the JSON envelope shape in `data`.
    Keep `MCP_ROW` parsing in `engine/rexx/output.py`; use `addMcpErr`/`addMcpWarn`/`addMcpInfo`
    and `data.warnings`.
- Session 2026-12-04 (JES2 cleanup):
  - Reduced JES2 to `JESLJ000` only. `JESLJ001`, `JESDG000` and `JESDG001` deleted.
  - Architect body adopted: queues `ST`/`DA`, `E03` guard, `JNAME.0` row count, `ST`/`DA` flows.
  - Message levels `E`/`W`/`I`; `addMcpMsg` renamed to `addMcpErr`; `MCP_MSG` replaces `MCP_TEST` for
    messages. `engine/rexx/output.py` and `data.warnings` added. 39 unit tests pass.
  - Pending: restart the MCP server and re-validate `JESLJ000` on VS01.
  - Docs updated: `PLANNING/jes2_session_summary.md`, `PLANNING/jes2_migration_v1_to_v2.md`.
- Session 2026-12-04 (JES2 `jes2_list_jobs` implementation):
  - `JESLJ000` body closed. Owner and system filters checked in REXX (`MOD - P700` blocks):
    owner by `OWNERID`, system by `SYSNAME`. In ST, rows without `SYSNAME` are excluded with `JESLJW01`.
    Live: `OPCT` returns 27 rows; `IBMUSER` returns `KHERRR` only.
  - Python `modules/jes2/jes2.py`: `jes2_list_jobs` with `@contract`, input validation, `LIMIT = limit + 1`,
    trim and `truncated`, `job_status` per row, warnings in `data.warnings`.
    Zero rows: `ok` with info code `JESLJI01`. REXX errors (`JESLJE01/02/03`) map to `status: error`, `zos_code: null`.
  - Shared runner extracted to `engine/rexx/runner.py` (`execute_rexx`); `uss.py` now uses it.
  - `loader.py`: placeholder patterns for `JOB_NAME`, `JOB_ID`, `OWNER`, `SYSTEM_NAME`, `QUEUE`, `LIMIT`.
  - `jes2.yaml` `errors` block, `engine/code.csv` rows for JES2, `server.py` `IMPLEMENTATIONS["jes2"]`.
  - Tests: `tests/test_jes2.py` (7 cases). Full suite 46 OK. Live call on VS01 OK (`KH*`/`OPCT`, `limit=3`, `truncated: true`).
  - Pending: set `MCP_MODULES=uss,jes2` in `.env` and restart the MCP server to see the tool from the client.
    Then live checks: DA queue, `E03`, `E02`, `JESLJI01`, `JESLJW01`, owner/system filters.
  - `PLANNING/jes2_session_summary.md` and `PLANNING/rexx_template_actor.md` still need updating (`addMcpMsg` note).
- Session 2026-12-04 (live checks `jes2_list_jobs`, `.env` `MCP_MODULES=uss,jes2`):
  - `.env` updated; server refreshed and exposes `jes2_list_jobs`. Unit tests: 46 OK.
  - Live `queue=DA`: `ok`, 3 rows (`*MASTER*`, `PCAUTH`, `RASP`), `system_name` VS01.
  - Live `owner=NOEXISTE`: `ok`, `code: JESLJI01`, `total: 0`, `truncated: false`.
  - Live `KH*`/`OPCT`, `limit=3`: `ok`, `truncated: true`, `system_name` null in ST rows.
  - Pending: `E03`, `E02`, `JESLJW01` (system filter), `JESLJE03` (unsupported queue).
- Session 2026-12-04 (jes2 review follow-up):
  - `rexcode` resolved (option A): loader accepts optional `rexcode`, `jes2.yaml` declares `rexcode: JES`. 47 tests OK.
  - `JESLJ001.rexx` created: `W01` emitted after the row loop only when a row without SYSNAME was skipped. `JESLJ000` kept for rollback.
  - `jes2.py`, `jes2.yaml` and `engine/code.csv` point to `JESLJ001`. Changes not committed.
  - SDSF `isf*` variables are SDSF special variables, not dead code (corrected from earlier note).
  - Live check of `system_name=VS01` and `VXXX` done on the old body (3 rows and 0 rows); the new body needs an MCP refresh before its live check.
  - Open topics: `PLANNING/jes2_temas_pendientes.md`.
