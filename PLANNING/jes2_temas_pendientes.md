# jes2 - pending topics (status 2026-12-05)

Review of `modules/jes2/` (`jes2.py`, `jes2.yaml`), `engine/rexx/templates/JESLJ003.rexx`
and `tests/test_jes2.py` against `DOC/standards/MODULE_STANDARD.md` and
`DOC/standards/TOOL_STANDARD.md`. Status at review: 57 unit tests OK (whole suite).
Uncommitted: 26 modified files (code, tests, docs). Live checks last run 2026-12-04.

## 1. Module `rexcode` (resolved in code, not committed yet)

- Decision: option A. `docstrings/loader.py` accepts an optional `rexcode` (three uppercase
  letters) and checks that every `rexname` starts with it (lines 187-193). `jes2.yaml` declares `rexcode: JES`.
- Resolved for `uss` (2026-12-04): `uss` is the internal dev toolkit, not a shippable module.
  It declares no `rexcode`, and its `dev_tool` entries no longer need `rexname`. Standards updated in
  `TOOL_STANDARD.md` and `DOCSTRINGS.md`. `copilot-instructions.md` records the scope of the uss module.
- Tests: two cases in `tests/test_catalog.py`.


- **Standard:** `MODULE_STANDARD.md` (Folder layout) says each module declares a `rexcode`
  (three uppercase letters, unique across modules). `TOOL_STANDARD.md` checklist item 7 says
  every `rexname` starts with the module `rexcode`. Example: `rexcode: RAC` in the racf YAML.
- **Code:** `docstrings/loader.py` defines `MODULE_KEYS = {"module", "description", "tools"}`.
  Any `rexcode` key fails the loader with "unknown keys". `jes2.yaml` has no `rexcode`.
- **Effect:** the standard asks for a key the loader rejects, so no module can declare it.
  The prefix rule (`rexname` starts with `rexcode`) is not enforced anywhere in code.
- **Options:**
  - A. Accept `rexcode` in `MODULE_KEYS`, require `^[A-Z]{3}$`, and check that every
    `rexname` starts with it. Add `rexcode: JES` to `jes2.yaml`. Code change in the loader.
  - B. Remove the `rexcode` requirement from both standards. Doc change only.
  - C. Keep as is and record the gap.
- **Recommendation:** A, because it is the only link between a module and its REXX names.

## 2. Per-module limit parameter (decision taken, OPEN: not documented yet)

- `MODULE_STANDARD.md` (Configuration) recommends per-module limits in `config.py` and `.env`.
- Decision: `limit` stays a tool parameter for `jes2_list_jobs` (default 100, in `jes2.yaml`
  and `jes2.py`). The standard's recommendation is not applied to this module.
- To do: record the deviation in the standard or in `DOC/CONFIG.md` (not done; `CONFIG.md` has no mention yet).

## 3. Moved out: `zos_code` for `JESLJE02` (tested on other modules later)

Removed from this list on 2026-12-04 by the owner; tracked in the owner's own notes.

## 4. `JESLJW01` (closed; final decisions in item 10)

- Live 2026-12-04: VS01 OK without `JESLJW01` (on JESLJ001). VXXX with 0 rows still emitted `JESLJW01`
  (historical; fixed by item 10).
- Live with JESLJ002, limit=2, VS01: `returned: 2`, `matched: 39`, `JESLJW01` still emitted (historical).

## 4.1 Resolved: `JESLJW01` now means "query returned no rows" (JESLJ003)

The text below is the analysis that led to the change; the final decisions are in item 10.

- The text "Rows without SYSNAME were excluded by the system_name filter" suggests that results the
  user asked for were lost. In fact those rows could never match `system_name`.
- Keep two messages apart: one for rows excluded by `system_name` (no SYSNAME), and another for rows
  left out by `limit`. `limit` is already reported by `truncated`, `matched` and `returned`.
- Proposed text: "Some rows were not evaluated for system_name because SDSF returned no SYSTEM name for them;
  they could not match the requested filter."
- Changing the text means a new REXX body version (`JESLJ003`, per `TOOL_STANDARD.md`).

- Live check 2026-12-04, `queue=ST`, `system_name=VS01`: 3 rows returned, all with
  `system_name: VS01`, and `JESLJW01` was emitted anyway.
- The warning is emitted whenever `target_system <> ""` in ST (`JESLJ000.rexx`, `W01`).
  It should be emitted only when at least one row without SYSNAME is skipped.
- The text "system_name is not returned by SDSF in queue ST" is also inaccurate: SDSF does
  return SYSNAME for some ST rows. Fix the wording in `jes2.yaml`, `engine/code.csv` and the REXX.
- A change to the REXX body needs a new body version (`VVV`) per `TOOL_STANDARD.md`.

## 5. Dangling reference in `when_not_to_use`

- `jes2.yaml` mentions `jes2_read_job_output`, which is not implemented yet.
- Keep the reference until that tool exists; then check it again.

## 6. ~~Unused variables in `JESLJ000.rexx`~~ (corrected: NOT dead code)

- Lines 20-27 set the SDSF special variables `isfprefix` (PREFIX), `isfowner` (OWNER),
  `isfsysname` (SYSNAME) and `isffilter` (FILTER). `ISFEXEC` reads them. REXX names are
  case-insensitive, so they are the same variables as `ISFPREFIX`, `ISFOWNER`, and so on.
  Source: IBM Docs, "Special variables for panels and panel commands" and
  "Special variables for SDSF function".
- So the filters run server-side in SDSF, and `match_pattern` in the loop filters again.
  The loop check is redundant but harmless. Do not remove these lines.
- Consequence for item 4: with `isfsysname` set, SDSF returns only rows of that system, so
  rows without SYSNAME are unlikely. Re-check the `W01` condition against this before changing it.

## 7. ~~`ValueError` from `parse_output` maps to `INVALID_INPUT`~~ (resolved)

- Applied: `engine/rexx/output.py` raises `RexxOutputError` (line 23), also for `UnicodeDecodeError` in `_decode` (line 73);
  `jes2.py` line 76 logs it and returns `INTERNAL_ERROR`.
- Not observed in the audit logs; this is a latent-path fix.
- Note: the unknown-message-level `ValueError` at `output.py:64` is still a `ValueError`. Not reached by the jes2 path; no action.

- `engine/rexx/output.py` raises `ValueError` for an unknown message level. `@contract` maps
  every `ValueError` to `INVALID_INPUT`, so an internal parse failure is reported as bad input.
- Also `_decode` (cp037) can raise on odd bytes. Both should be `INTERNAL_ERROR`.
- Fix: raise a dedicated exception in `output.py` and handle it in `jes2.py` as `fail("INTERNAL_ERROR")`.

## 8. ~~Minor~~ (discarded, 2026-12-04)

- `info` branch in `jes2.py` kept on purpose: `addMcpInfo` is part of the universal REXX footer
  (`_footer.rexx`), and the branch is shared by the template pattern for the ~60 tools to come.
- `ValueError` → `INVALID_INPUT` is the documented contract (`DOC/CONTRACT.md`, "Decorator behavior").
  `TOOL_STANDARD.md` has no `INVALID_INPUT` example, so there is no deviation. No action.

## 9. Closing (OPEN)

- Commit the 26 pending files with the Co-authored-by trailer, after reviewing the decisions above.
- Add a dated line to `PLANNING/bitacora.md` (append only) with the commit hash. The old `BITACORA.md`
  no longer exists; a previous docs commit (`cede619`) wrote to it.
- Update the jes2 status in the sprint plan once it is restored.

## 10. Decisions and results (2026-12-04, live-checked after MCP refresh)

- `system_name` with `queue = ST` is rejected with `INVALID_INPUT` in `jes2.py` before calling z/OS.
  Reason: ST rows come back without SYSNAME, so the filter can never match (live: `KH*` in ST
  returned 32 rows with `system_name: null` for both `VS01` and `VXXX` in TSO and 0 rows in the tool).
- `JESLJW01` is emitted only when `matched = 0`, in ST and DA, with text
  "The query returned no rows; check the filters." The `sysname_skipped` logic is gone from
  `JESLJ003.rexx`. `JESLJ002` is kept for rollback.
- Live checks 2026-12-04: `KH*` + `JOB99999` in ST and DA returns `JESLJI01` with `JESLJW01`; `system_name=VS01`
  in ST returns `INVALID_INPUT`. Code verified 2026-12-05: `jes2.py:63-64`, `JESLJ003.rexx:91`.
  The live checks were not re-run after the latest changes.
- `engine/contract.py`: the message and each hint end with a period before being joined. Fixes
  "…omit system_name Check parameter…". Affects all modules; test expectation updated.
- Still open: item 2 (limit deviation not documented), item 5 (dangling `jes2_read_job_output`),
  item 9 (commit and bitácora line). Items 1, 4, 6, 7, 8 and 10 are resolved in code.
- Observed in DA: `job_id` and `owner` come back null for active address spaces. OPEN, not yet investigated.
