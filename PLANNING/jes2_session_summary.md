# JES2 `jes2_list_jobs`: session summary (2026-12-04)

## Current state (snapshot)

- REXX body: `engine/rexx/templates/JESLJ000.rexx`, the only JES2 body. `JESLJ001`,
  `JESDG000` and `JESDG001` were deleted (temporary or superseded).
- Queues: only `ST` and `DA`. Any other value fails with `E03` before `ISFCALLS ON`.
- Two flows in the body:
  - `ST`: `STATUS` = `PHASENAME`, `RETCODE` from the stem.
  - `DA`: `STATUS` = `ACTIVE`, `RETCODE` empty.
- Row contract: `MCP_ROW|` with 7 hex fields: `JNAME|JOBID|OWNERID|STATUS|JCLASS|RETCODE|SYSNAME`.
- Messages: `MCP_MSG|<pref><level><nn>|<hex>`, emitted by `addMcpErr`, `addMcpWarn` and
  `addMcpInfo` in `engine/rexx/templates/_footer.rexx`. `addMcpMsg` no longer exists.
- Python: `engine/rexx/output.py` parses rows and messages. `engine/contract.py` puts
  warnings in `data.warnings`. Informational text goes in `message`.
- `modules/jes2/jes2.yaml`: `queue` documents ST and DA only; `truncated` means more rows
  matched than `limit`.
- `modules/jes2/jes2.py`: banner only, no tool implementation yet.
- Unit tests: 39 pass.

## Findings on VS01

- `STATUS` is empty in every sampled row (ST, O, DA). Use `PHASENAME` for ST.
- `SYSNAME` is populated only on active jobs (`DUMPSRV`, DA).
- `EXECSYS` does not exist in ST, O or DA.
- `RETCODE` is populated for finished jobs (`CC 0000`, `JCL ERROR`). Empty for active jobs.
- Each queue returns different columns (`QUEUE` and `PHASENAME` are absent in O).
- `KHERRR` in ST: `PHASENAME` = `AWAITING OUTPUT`, `RETCODE` = `JCL ERROR`.
- `DUMPSRV` in DA has empty `JOBID`, `OWNERID` and `JCLASS`. Open: confirm whether this is normal for started tasks.

## Validation status

- Before the message rename, `JESLJ000` was validated on VS01: `KH*` in ST (`KH0200`),
  `D*` in DA (`DUMPSRV`, `DEMPAS`, `DSFS`, `DBD1MSTR`), and the `E03` path for queue `O`.
- Not yet re-validated after the `addMcpErr` rename and the `MCP_MSG` change. Requires
  restarting the MCP server so `uss.py` loads the new `MSG_KEYWORD`.

## Open

- Restart the MCP server and re-run the VS01 checks (ST, DA, `E03`, `E02`).
- Placeholder validation (`JOB_NAME`, `JOB_ID`, `OWNER`, `SYSTEM_NAME`, `QUEUE`, `LIMIT`)
  is not yet in Python (`engine/rexx/loader.py` or `modules/jes2/jes2.py`).
- Python `jes2_list_jobs`: fetch `limit + 1`, trim to `limit`, set `truncated`. Next session.
- Confirm `DUMPSRV` JOBID, OWNERID and JCLASS empty in DA.
- `PLANNING/rexx_template_actor.md` still mentions `addMcpMsg`.
