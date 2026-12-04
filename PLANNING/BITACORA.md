# Bitácora

## 2026-12-04

- Session 2026-12-04 (jes2_list_jobs debugging, still open):
  - Tool `jes2_list_jobs` under review. Open topics and decisions are in `PLANNING/jes2_temas_pendientes.md`.
  - Done: `JESLJ002` (`matched` via `MCP_CNT`, `returned`), crash envelope with `zos_code` from native code, `INTERNAL_ERROR` hint in brackets.
  - Pending: `JESLJW01` wording and warning scope (item 4.1), `ValueError` mapping (item 7), minor items (8). Commit after everything is debugged.
- Session 2026-12-04 (jes2 JESLJW01 and system_name, closed):
  - Live tests showed `system_name` never matches in ST (rows come back without SYSNAME). `jes2.py` now rejects it with `INVALID_INPUT` in ST.
  - New body `JESLJ003.rexx` (`JESLJ002` kept for rollback). `JESLJW01` now means "query returned no rows", emitted in ST and DA. Message updated in `code.csv` and `jes2.yaml`.
  - `engine/contract.py`: message and hints end with a period before joining. Test expectation updated. 50 unit tests OK; MCP refreshed and checked live.
  - Pending: item 7 (`ValueError` to `INTERNAL_ERROR`), item 5, item 8, and the commit. Details in `PLANNING/jes2_temas_pendientes.md` item 10.
- Session 2026-12-04 (jes2 item 7, closed; older entries in `PLANNING/BITACORA_HISTORICO.md`):
  - `engine/rexx/output.py`: `RexxOutputError` replaces `ValueError` for malformed REXX stdout; it carries the offending line. `jes2.py` logs it and returns `INTERNAL_ERROR`. Tests: 52 OK.
  - `PLANNING/jes2_temas_pendientes.md` item 7 marked resolved. Commit still pending until all jes2 topics are closed.
  - Next: item 1 (`rexcode` on `uss`), then item 8 (minor), item 5 (dangling reference) and the DA `job_id`/`owner` null observation.
- Session 2026-12-04 (item 1 closed, uss scope):
  - `uss` is the internal dev toolkit, not a shippable module. Its `rexname` entries were removed: `rexname` is now required only for business tools (`docstrings/loader.py`, `TOOL_STANDARD.md`, `DOCSTRINGS.md`). New test in `tests/test_catalog.py`. 53 tests OK.
  - `.github/copilot-instructions.md` gained a section on the uss scope (internal, removed from release).
  - Pending: item 8 (minor), item 5 (dangling `jes2_read_job_output` reference), DA `job_id`/`owner` nulls, item 9 (commit).
- Session 2026-12-04 (jes2 closing, item 9):
  - Item 8 discarded: the `info` branch in `jes2.py` stays because `addMcpInfo` is part of the universal REXX footer, reused by the ~60 tools to come. `ValueError` to `INVALID_INPUT` is the documented contract (`DOC/CONTRACT.md`).
  - Commit `5d08b65` "Add jes2_list_jobs on the REXX template actor" (all changes except `copilot-haiku.sh`). 53 unit tests OK.
  - `PLANNING/sprint-1.md`: jes2 status set to in progress, `jes2_read_job_output` next.
  - Pending: item 5 (`jes2_read_job_output` reference, closes with that tool), DA `job_id`/`owner` nulls.
