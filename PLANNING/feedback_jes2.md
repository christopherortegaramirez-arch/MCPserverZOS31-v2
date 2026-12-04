# JES2 `jes2_list_jobs`: feedback for architecture review

Status: REXX body under test on VS01 (lab). Python implementation not started.
Scope: `jes2_list_jobs` body `JESLJ000` (v1) and `JESLJ001` (v2, adds `isfcols`).

## Test harness

- Tool: `uss_run_rexx_template` (`modules/uss/uss.py`, dev tool, risk red, registered only with `MCP_DEV_TOOLS=true`).
- It renders `_header.rexx` + `<template>.rexx` + `_footer.rexx`, uploads the script to a temporary file in USS (heredoc with random token), runs it and removes it.
- Placeholders are passed as a JSON object. Empty string means "no filter".
- `base64` is not installed on the lab USS (`FSUM7351 not found`), so the transport is a heredoc.

## Results on VS01

| Test | Template | Placeholders | Result |
|---|---|---|---|
| 1 | JESLJ000 | no filter, ST, LIMIT 100 | RC=0, rows returned |
| 2 | JESLJ000 | `JOB_NAME=KH*`, ST | RC=0, 27 rows (e.g. `KH0200`) |
| 3 | JESLJ000 | `JOB_NAME=KH*`, DA | RC=0, 0 rows (expected: no matching active jobs) |
| 4 | JESLJ000 | `JOB_NAME=KH*`, O | RC=0, rows returned |
| 5 | JESLJ000 | `JOB_NAME=D*`, DA | RC=0, 9 rows (e.g. `DUMPSRV`) |
| 6 | JESLJ001 | `JOB_NAME=KH*`, ST | RC=0, same 27 rows, same empty columns |

Wildcard prefix and queue selection work. The `isfcols` addition did not change the output.

## Fields without data

Each row is returned as seven hex fields: `JNAME|JOBID|OWNERID|STATUS|CLASS|RETCODE|SYSPLEX`.

- `JNAME`, `JOBID`, `OWNERID`: populated.
- `STATUS`: empty in every row, in ST, DA and O.
- `CLASS`: empty in every row.
- `SYSPLEX`: empty in every row.
- `RETCODE`: empty for active jobs (DA), as expected. Populated (`CC 0000`) for some ST rows.

## Open issues

1. **`STATUS`, `CLASS`, `SYSPLEX` are empty.** Setting `isfcols` before `ISFEXEC` (JESLJ001) did not fix it. Either `ISFEXEC` does not expose these columns under the stem names used (`STATUS.`, `CLASS.`, `SYSPLEX.`), or the column variable is named differently. Next step: a diagnostic body that lists the stems actually set after `ISFEXEC`. Not done yet; needs a decision.
2. **Row count vs. LIMIT.** The loop condition `if emitted > max_rows then leave` lets `LIMIT + 1` rows through when more rows exist. This is not measured yet. It may be intended for truncation detection (the migration plan asks for a `truncated` flag via `limit + 1`). Decide whether the body or the Python layer owns this.
3. **Placeholder validation.** The strict patterns are not yet in `engine/rexx/loader.py`. The diagnostic tool currently inserts values as-is (lab use only).
4. **Versions.** `JESLJ000` stays as v1 for reference. `JESLJ001` is the candidate. `modules/jes2/jes2.yaml` still points to `JESLJ000`; no YAML change made.

## Decisions needed

- Approve the diagnostic body to inspect SDSF stem names (issue 1).
- Decide whether `LIMIT + 1` is the intended truncation mechanism (issue 2).
- Confirm that the diagnostic tool stays a dev tool and does not change the loader or the catalog.
