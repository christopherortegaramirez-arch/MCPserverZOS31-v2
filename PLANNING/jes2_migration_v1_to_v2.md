# JES2 migration v1 -> v2 (plan)

Status: in progress. The `jes2` module skeleton exists and the REXX body `JESLJ000` of
`jes2_list_jobs` is validated on VS01 for ST and DA (re-validation pending after the
message rename). Python implementation not started. Part of Phase 2 (tracer bullet).
Snapshot and open items were in the removed `jes2_session_summary.md`; see the bitácora.

## Progress (2026-12-04)

- `modules/jes2/` created: `__init__.py`, `jes2.py` (banner only) and `jes2.yaml`.
- `jes2_list_jobs` in the YAML, `rexname` `JESLJ000`, risk green. Parameter order:
  `job_name`, `job_id`, `queue`, `owner`, `system_name`, `limit`. `limit` defaults to 100
  and has no maximum (v1 `MAX_JOB_RESULTS` is dropped). `queue` accepts `ST` and `DA` only.
- `docstrings/loader.py` requires `rexname` (`MMMTTVVV`). `uss_run_command` has
  `rexname` `USSRC000` only to compile: it is a diagnostic back door and has no REXX.
- REXX body `engine/rexx/templates/JESLJ000.rexx` (body only; header and footer are
  common). Placeholders: `JOB_NAME`, `JOB_ID`, `QUEUE`, `OWNER`, `SYSTEM_NAME`, `LIMIT`.
  Two flows: ST reads `PHASENAME` and `RETCODE`; DA sets `ACTIVE` and an empty `RETCODE`.
  Row cap: `if emitted >= max_rows then leave`. Python will pass `limit + 1`.
- Field mapping fixed on VS01: `CLASS.` -> `JCLASS.`, `SYSPLEX.` -> `SYSNAME.`. `STATUS.`
  is not used; ST takes `PHASENAME.`.
- Messages: `addMcpErr`, `addMcpWarn` and `addMcpInfo` in `_footer.rexx` emit `MCP_MSG|`
  lines. `MCP_TEST` stays the diagnostic keyword only.
- Python: `engine/rexx/output.py` parses `MCP_ROW` and `MCP_MSG` (EBCDIC via `cp037`).
  `engine/contract.py` carries warnings in `data.warnings`; `E` is an error, `W` a
  warning and `I` an informational message (in `message`).
- `_footer.rexx`: `onSyn` variable renamed from `txt` to `synTxt`, so it no longer
  breaks `mcpMsg.v.txt` in `finish`.

## Open points from the VS01 tests

- `STATUS` is empty in every sampled row (ST, O, DA). Resolved: ST uses `PHASENAME`
  for the state; DA uses `ACTIVE`.
- `SYSNAME` is populated only on active jobs. Consistent with the architect's note.
- `EXECSYS` does not exist in ST, O or DA. Not used.
- `RETCODE` is empty in `DA` (active jobs have no return code yet). Expected.
- `DUMPSRV` in DA has empty `JOBID`, `OWNERID` and `JCLASS`. To confirm.
- Placeholder validation for `JOB_NAME`, `JOB_ID`, `OWNER`, `SYSTEM_NAME`, `QUEUE` and
  `LIMIT` is not yet in Python.
- The v1 docstring says `estado`, `clase` and `sysplex` are null; the parser may fill
  them. To check against `_ref_v1/engine/jes2.py`.


## Analysis: v1 `listar_jobs` (current state)

Analysis only. Source: `_ref_v1/server.py` line 1393 (decorator at 1392) and
`_ref_v1/engine/jes2.py` line 1426. Read-only SDSF query.

### Flow

1. **Input validation (Python)**, `engine/jes2.py`:
   - `normalizar_y_validar_patron_job` (line 62): `job_name`, `job_id`, `owner`,
     `system_name` accept 1 to 8 chars from `A-Z 0-9 $ # @ *`, no `**`. Upper-cased.
   - `validar_limite_jobs` (line 86): 1 to `MAX_JOB_RESULTS`; `None` applies the maximum.
   - `normalizar_y_validar_cola_sdsf` (line 99): one of `ST DA H O I AS PS`; `None`
     uses `settings.default_sdsf_queue`.
   - Any failure returns `motivo=INVALID_ARGUMENT` without reaching z/OS.
2. **REXX generation**, `construir_script_listar_jobs_rexx` (line 417). The REXX is a
   Python string template (`rexx_body`). The wrapper writes it to a temporary
   `/tmp/_mcp_jes2_*.rexx` via a heredoc with a random token, runs it with the
   arguments (`-` stands for "no filter"), then `rm -f`. This follows the ephemeral
   REXX rule, but the `rm` is not guaranteed if the shell dies mid-run.
3. **SDSF execution (REXX)**: `ISFCALLS ON`; sets `ISFPREFIX` (job_name), `ISFOWNER`,
   `ISFSYSNAME` and, for exact JOBIDs only, `ISFFILTER`; then `ISFEXEC <queue>`.
   Rows are filtered again in REXX with `match_pattern` (job_name, job_id). Each
   match emits `MCPJES2|<hex fields>`; the loop stops at `max_rows`. Errors emit
   `MCPJES2_DIAG|<rc>|<hex>`.
4. **Parsing (Python)**, `parsear_salida_listar_jobs` (line 919): splits 10 fields
   per row, decodes hex with the configured codepage (`_decode_rexx_hex`, line 896).
   Diagnostics are collected into `diagnostico`.
5. **Result**: `error`, `motivo`, `total`, `jobs`, `limite_aplicado`, the `*_consultado`
   echoes and `diagnostico`. Each call writes an audit event (`LIST_JOBS`).

### Error mapping

- `INVALID_ARGUMENT`: validation failed (no z/OS call).
- `NOT_AUTHORIZED`: `ICH408I` or "insufficient access authority" in diagnostics.
- `SDSF_ERROR`: diagnostics mention `ISFCALLS` or `SDSF`.
- `ERROR_RC_<rc>`: any other non-zero RC.
- `SDSF_RESPONSE_INVALID`: parser rejected the output.
- `JOB_NOT_FOUND`: success with zero rows (`error=false`).
- Infrastructure exception: returns an error without a `motivo` set to a z/OS code.

### Findings to carry into v2

- **Docstring inaccuracy**: it says `estado`, `clase` and `sysplex` are always null.
  The parser fills them from STATUS, CLASS and SYSPLEX. Only `abend`, `fecha`, `hora`
  and `diagnostico` are null (`abend` is hard-coded to None).
- **No truncation flag**: a result with exactly `limite` rows cannot be told apart
  from a truncated one. v2 must derive `truncated` from the envelope contract
  (for example by fetching `limite + 1`).
- **Likely dead code**: `isffiltermode` is not a documented SDSF variable. Confirm on
  Hercules before dropping it.
- **Double filtering**: job_name and job_id are filtered by SDSF and again by
  `match_pattern`. Redundant but correct; keep the REXX-side filter as the safety net
  for wildcard JOBIDs.
- **Injection safety**: every value is validated by regex before being placed in the
  single-quoted wrapper, so no shell injection path exists through these parameters.
- **Audit detail**: the `job_id` error message uses `job_id_normalizado`, which is
  `None` when no filter is given. Message text should be reviewed in v2.

### REXX script (v1 `listar_jobs`)

Source: `_ref_v1/engine/jes2.py`, `construir_script_listar_jobs_rexx`, line 417.
The script is a Python string template (`rexx_body`). `__SDSF_QUEUE__` is replaced
at build time with the validated queue (ST, DA, H, O, I, AS or PS). The Python side
passes the filters as positional arguments: `-` means "no filter".

Arguments, in order (`parse arg`): `target_job_name target_job_id max_rows target_owner target_system_name`.

```rexx
/* REXX */
parse arg target_job_name target_job_id max_rows target_owner target_system_name
numeric digits 10

if target_job_name = "-" then target_job_name = ""
if target_job_id = "-" then target_job_id = ""
if target_owner = "-" then target_owner = "*"
if target_system_name = "-" then target_system_name = "*"

final_rc = 0
isf_active = 0

signal on error name unexpected_error
signal on halt name unexpected_halt
signal on novalue name unexpected_novalue
signal on syntax name unexpected_syntax

isf_calls_rc = isfcalls("ON")
if isf_calls_rc <> 0 then do
  final_rc = isf_calls_rc
  say "MCPJES2_DIAG|" || final_rc || "|" || c2x("ISFCALLS_ON_FAILED")
  exit final_rc
end
isf_active = 1

isfcols = "JNAME JOBID OWNERID STATUS CLASS RETCODE SYSPLEX"
isfprefix = "*"
if target_job_name <> "" then isfprefix = target_job_name
isfowner = target_owner
isfsysname = target_system_name
isffilter = ""
if target_job_id <> "" then do
  if pos("*", target_job_id) = 0 then do
    isffilter = "JOBID EQ " || target_job_id
    isffiltermode = "AND"
  end
end
address SDSF
"ISFEXEC __SDSF_QUEUE__"
sdsf_rc = rc
if sdsf_rc <> 0 then do
  final_rc = sdsf_rc
  message = ""
  if symbol("ISFMSG.0") = "VAR" then do
    do m = 1 to isfmsg.0
      message = message || " " || isfmsg.m
    end
  end
  if message = "" then message = "ISFEXEC_QUEUE_FAILED"
  say "MCPJES2_DIAG|" || final_rc || "|" || c2x(strip(message))
  signal cleanup
end

row_count = 0
if symbol("JOBID.0") = "VAR" then row_count = jobid.0

emitted = 0
do i = 1 to row_count
  if target_job_name <> "" then
    if match_pattern(jname.i, target_job_name) = 0 then iterate
  if target_job_id <> "" then
    if match_pattern(jobid.i, target_job_id) = 0 then iterate
  emitted = emitted + 1
  say "MCPJES2|" || c2x(stem_value("JNAME." || i)) || "|" || ,
      c2x(stem_value("JOBID." || i)) || "|" || ,
      c2x(stem_value("OWNERID." || i)) || "|" || ,
      c2x(stem_value("STATUS." || i)) || "|" || ,
      c2x(stem_value("CLASS." || i)) || "|" || ,
      c2x(stem_value("SYSPLEX." || i)) || "|" || ,
      c2x(stem_value("RETCODE." || i)) || "|" || ,
      c2x("") || "|" || c2x("") || "|" || c2x("")
  if emitted >= max_rows then leave
end

cleanup:
if isf_active = 1 then isf_calls_off_rc = isfcalls("OFF")
exit final_rc

unexpected_error:
final_rc = 16
say "MCPJES2_DIAG|" || final_rc || "|" || c2x("REXX_ERROR")
signal cleanup

unexpected_halt:
final_rc = 16
say "MCPJES2_DIAG|" || final_rc || "|" || c2x("REXX_HALT")
signal cleanup

unexpected_novalue:
final_rc = 16
say "MCPJES2_DIAG|" || final_rc || "|" || ,
    c2x("REXX_NOVALUE " || condition("D") || " " || condition("I"))
signal cleanup

unexpected_syntax:
final_rc = 16
say "MCPJES2_DIAG|" || final_rc || "|" || c2x("REXX_SYNTAX")
signal cleanup

stem_value:
parse arg stem_name
if symbol(stem_name) = "VAR" then return value(stem_name)
return ""

match_pattern:
parse arg value, pattern
if pos("*", pattern) = 0 then return value = pattern

if left(pattern, 1) <> "*" then do
  first_wildcard = pos("*", pattern)
  initial = left(pattern, first_wildcard - 1)
  if left(value, length(initial)) <> initial then return 0
  value = substr(value, length(initial) + 1)
  pattern = substr(pattern, first_wildcard)
end

do while pattern <> ""
  if left(pattern, 1) = "*" then pattern = substr(pattern, 2)
  if pattern = "" then return 1

  next_wildcard = pos("*", pattern)
  if next_wildcard = 0 then do
    if right(value, length(pattern)) = pattern then return 1
    return 0
  end

  segment = left(pattern, next_wildcard - 1)
  segment_position = pos(segment, value)
  if segment_position = 0 then return 0
  value = substr(value, segment_position + length(segment))
  pattern = substr(pattern, next_wildcard)
end
return 1
```

Wrapper executed over SSH (Python, same function):

```sh
cat << __EOF_JES2_<8 hex chars>__ > '/tmp/_mcp_jes2_<ms>_<4 hex>.rexx'
<rexx_body>
__EOF_JES2_<8 hex chars>__
chmod +x '<temp_rexx>'
'<temp_rexx>' '<job_name|->' '<job_id|->' '<limite>' '<owner|->' '<system_name|->'
RC_EXEC=$?
rm -f '<temp_rexx>'
exit $RC_EXEC
```

Notes for v2:

- `isfcols`, `isfprefix` (used), `isffilter` (used) and `isffiltermode` (not an SDSF
  variable, see findings) are the SDSF filter inputs. `isfcols` is assigned but never
  used by `ISFEXEC`; confirm before dropping it.
- The `ISFEXEC` call uses no column or filter argument; SDSF applies the variables set
  above. Verify this on Hercules.
- `stem_value` and `match_pattern` are internal subroutines: they live in the same REXX
  file and are called with `call`-less syntax (`stem_value(...)`), which REXX allows
  for internal functions.
- Hex encoding (`c2x`) is deliberate: it keeps SDSF data independent of the USS session
  codepage and of the field delimiter.

## Context

- Module name: `jes2`, matching the file `jes2.py` and the z/OS command family
  (`$PJES2`). Tool prefix: `jes2_`, per `DOC/standards/TOOL_STANDARD.md`.
- Governance rule 2 and the tool standard use `jes2_` as the example prefix (updated).
- v1 exposed four JES tools. Two of them (`preparar_sometimiento` and
  `confirmar_sometimiento`) were a stateful two-step submit with an approval token.
  Under the stateless architecture (rule 3), that pair becomes a single tool.
- Parameter names change from Spanish (v1) to English (v2), as required by rule 4.
- Naming, YAML and envelope rules: `DOC/standards/TOOL_STANDARD.md`.

## v1 source

| v1 tool | `_ref_v1/server.py` | Implementation in `_ref_v1/engine/jes2.py` |
|---|---|---|
| `listar_jobs` | line 1393 | `listar_jobs`, line 1426 |
| `leer_salida_job` | line 1455 | `leer_salida_job`, line 1269 |
| `preparar_sometimiento` | line 1520 | `preparar_sometimiento`, line 207 (removed in v2) |
| `confirmar_sometimiento` | line 1559 | `confirmar_sometimiento`, line 280 (becomes `jes2_submit_job`) |

Not exposed in v1: `listar_salidas_job` (`engine/jes2.py`, line 1167). It has no
`@mcp.tool()` in `server.py`. Decide in the next session whether to add it as an
extra tool.

## Target tools

| # | Tool | Risk | Description | Parameters (name, type, required, default) |
|---|---|---|---|---|
| 1 | `jes2_list_jobs` | green | Lists jobs, STCs and TSUs in a SDSF queue. Read-only. | `job_id` (string, no, null), `limit` (integer, no, null), `queue` (string, no, null), `job_name` (string, no, null), `owner` (string, no, null), `system_name` (string, no, null) |
| 2 | `jes2_read_job_output` | green | Reads the SPOOL log of an exact JOBID, by DDNAME. Read-only. | `job_id` (string, yes), `ddname` (string, no, null), `queue` (string, no, null) |
| 3 | `jes2_submit_job` | amber | Submits a JCL member to JES2. Changes state. | `jcl_member` (string, yes) |

Parameter mapping (v1 -> v2): `job_id` = `job_id`, `limite` -> `limit`,
`cola` -> `queue`, `job_name` = `job_name`, `owner` = `owner`,
`system_name` = `system_name`, `ddname` = `ddname`, `miembro_jcl` -> `jcl_member`.

## Points to analyse in the next session

1. `jes2_submit_job`: v1 `_leer_miembro_jcl` (`engine/jes2.py`, line 168) decides
   whether `jcl_member` is a bare member name or a full dataset. Confirm before
   writing the YAML.
2. Whether the `jes2_submit_job` guardrails (JCL validation, `_validar_jcl_para_sometimiento`,
   line 142) move to Python in v2, unchanged.
3. The `truncated` flag for `jes2_read_job_output` with large SPOOL output.
4. The `not_found` path for `jes2_read_job_output` with a non-existent JOBID.
5. Whether `listar_salidas_job` becomes a fourth tool.
6. Risk filter test: with `MCP_MAX_RISK=green`, `jes2_submit_job` must disappear
   from the catalog.
7. Whether the REXX builders (`construir_script_*`, lines 417, 598, 758) can be reused as-is
   or need changes for the `daemon.py` transport.
