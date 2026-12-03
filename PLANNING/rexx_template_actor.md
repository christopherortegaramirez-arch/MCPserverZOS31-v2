# REXX template actor (design)

Status: design only. No code changes yet. Parked the JES2 migration
(`PLANNING/jes2_migration_v1_to_v2.md`) to focus on this actor first.

## Problem

In v1, every REXX script is a Python string built inline in the engine
(for example `construir_script_listar_jobs_rexx` in `_ref_v1/engine/jes2.py`,
line 417, and the builders at lines 598 and 758). Consequences:

- REXX cannot be read, linted or tested as REXX.
- Common parts are copied per builder: the `/* REXX */` header, `signal on
  error/halt/novalue/syntax` handlers, `ISFCALLS` on/off, and the `say` diagnostic
  protocol. Each builder uses its own prefix (`MCPJES2_`, `MCPJES2_SPOOL_`, ...).
- Values are injected into code with ad-hoc `.replace()` calls.
- A failure in the middle of a script can leave the caller with partial output and
  no structured diagnostic.

## Goal

A small, isolated Python helper that loads REXX templates from disk, fills explicit
placeholders with constants, and returns the final script. Templates stay readable
REXX files that can be edited, diffed and run on their own.

## Proposed layout

```text
engine/
  rexx/
    __init__.py          loader public API
    loader.py            reads, validates and renders templates
    templates/
      _common.rexx       shared prologue: header, signal handlers, diagnostic say
      jes2_list_jobs.rexx
      jes2_read_spool.rexx
```

Naming and placement must be checked against `DOC/standards/MODULE_STANDARD.md`
before implementation.

## Rules for templates

1. Every file starts with the header block below. It is kept small: no author or
   date, since those go stale in generated scripts.

   ```rexx
   /* REXX ***************************************************************/
   /* NAME   : DB2BOX00                                                  */
   /**********************************************************************/
     mRc = 0
     rexname = "DB2BOX00"
   ```

   `rexname` is 1 to 8 characters, validated by the loader. The common exit routine
   in `_common.rexx` uses it in the human-readable diagnostic line (for example
   `JES2LIST RC 16`), which is separate from the machine protocol lines.
   Line length: 72 characters maximum. This is an aesthetic style rule chosen by the
   author, not a technical limit, and it is checked by tests.
2. Placeholders use an explicit form `{{NAME}}`. Plain `$`, `*`, `%` and other
   REXX characters are never treated as placeholders.
3. Placeholders are only for constants known at build time (queue names, protocol
   prefixes, column lists). Runtime data (job names, JOBIDs, DDNAMEs, dataset names)
   is always passed as arguments and read with `parse arg`. This keeps values out of
   the code and removes most injection risk.
4. Shared handling lives in `_common.rexx` and is included through `{{COMMON}}` or a
   loader-level include. Templates do not redefine `signal on ...` themselves.
5. Diagnostics go through one routine with one prefix per protocol, for example
   `say "<PREFIX>_DIAG|" || rc || "|" || c2x(message)`. Hex encoding is kept, as in v1,
   so that the output does not depend on the USS codepage.

## Loader API (draft)

```python
render_template(name: str, **constants: str) -> str
```

- Reads `templates/<name>.rexx` once and caches the text.
- Replaces every `{{NAME}}` with the matching constant. Raises if a placeholder has
  no value, or if a value is passed that the template does not use.
- Raises if any `{{...}}` remains in the output.
- Validates constant values with a strict pattern before substitution (for example
  `^[A-Z0-9$#@]{1,8}$` for prefixes, or a closed list for queues).
- Never executes or writes anything. Writing to USS and cleanup stay in the
  existing wrapper code, which keeps the ephemeral-file rule.

## Error and diagnostic behaviour

Standard for every template (through `_common.rexx`):

- `signal on error`, `halt`, `novalue` and `syntax` jump to one common routine.
- That routine emits a single diagnostic line with the error code and REXX condition
  details (`condition("D")`, `condition("I")`), sets a fixed RC (16) and cleans up.
- Every template must reach cleanup on every path, so an error never leaves ISFCALLS
  or other state active.
- Python maps the diagnostic prefix and RC to the envelope error codes
  (`engine/code.csv`), so a failure is always structured, never a partial success.

## Testing (draft)

- Unit tests for the loader: missing placeholder, unused constant, leftover `{{`,
  invalid constant value, `/* REXX */` header present.
- Golden-file tests: rendered output for each template compared with a stored
  expected file.
- REXX logic is validated on the real z/OS (Hercules) during the tracer bullet, not in
  Python tests.

## Open questions

1. Final folder name and location under `engine/` (check `MODULE_STANDARD.md`).
2. Decided: `_common.rexx` is concatenated at render time. Templates live in a
   directory of the MCP and are never stored as members on z/OS.
3. Whether the diagnostic prefix is per module (`MCPJES2_`) or one shared prefix for
   all modules with a module field inside the line.
4. Packaging: confirm that `.rexx` templates are shipped with the Python package.
5. Messages in `engine/code.csv`: some z/OS commands print no message on success
   or failure (for example, a TSO LU for a missing user only returns NOT FOUND).
   Mapping those outcomes to `code.csv` entries keyed by `(module, tool, code)`
   could make REXX diagnostics structured without relying on the raw text. To be
   analysed per tool.

## Prologue and error handling (agreed, tested on VS01)

Skeleton shared by every template. `{{REXNAME}}` is replaced by the loader.

```rexx
/* REXX ***************************************************************/
/* NAME   : {{REXNAME}}                                               */
/**********************************************************************/
  mRc = 0
  rexname = "{{REXNAME}}"
  mcpMsg.0 = 0
  signal on syntax name onSyn
  signal on novalue name onNov
  /* tool body, ends with: call finish */

onSyn:
  call addMcpMsg 16, "SYNTAX line "sigl": "condition('C')" "condition('D')
  call finish

onNov:
  call addMcpMsg 16, "NOVALUE line "sigl": "condition('D')
  call finish

addMcpMsg: procedure expose mcpMsg.
parse arg vCode, vTxt
  x = mcpMsg.0 + 1
  mcpMsg.0 = x
  mcpMsg.x.code = vCode
  mcpMsg.x.txt = vTxt
return

finish:
  signal off error; signal off syntax; signal off novalue
  do v = 1 to mcpMsg.0
    say "MCPTSO_DIAG|" || mcpMsg.v.code || "|" || c2x(mcpMsg.v.txt)
  end
  exit 0
```

Rules derived from the tests:

- `expose mcpMsg.` needs the trailing dot to expose a stem. Without it the routine
  does not see the array.
- Compound tails must not match simple variable names. `mcpMsg.x.mRc` breaks
  because `mRc` is substituted with its value (`mcpMsg.1.0`). Use tails such as
  `.code` and `.txt`.
- `signal on error` does not trigger on TSO host commands, even with RC 4 or
  for an unknown command. After each host command: `mRc = RC`, then
  `if mRc <> 0 then call addMcpMsg mRc, ...`.
- `signal on syntax` and `signal on novalue` do trigger. `sigl` gives the line.
- Body must end with `call finish`, otherwise execution falls through into `onSyn`.
- `PROFILE MSGID` produces message IDs (`ICH30001I`) for RACF. Tested only with
  RACF. For other modules it is untested, so it lives in RACF templates for now.
- The exit code is always 0 on the normal path. Status travels in the message
  protocol, and Python builds the envelope (`DOC/standards/TOOL_STANDARD.md`).

## Test results (2026-12-03, VS01)

| Test | Result |
| --- | --- |
| Temp script in `/tmp`, executed, then removed | OK |
| `OUTTRAP` captures TSO output into a stem | OK |
| 2D array `mcpMsg.x.mRc` / `.mText` with `finish` | OK, after fixing `expose` and tails |
| `LU NOSUCHU1` | RC 4, `UNABLE TO LOCATE USER` |
| `LU NOSUCHUSERLONG` (9 chars) | RC 8, `INVALID USERID` |
| `LISTUSER NOSUCHU1` with `PROFILE MSGID` | RC 4, `ICH30001I` |
| `LISTUSER NOSUCHU1` without `PROFILE MSGID` | RC 4, text only |
| `signal on error` with TSO commands | Not triggered |
| `signal on syntax` with `x = 1/0` | Triggered, `sigl` 9 |
| Diagnostic line in EBCDIC hex (`c2x`) | Decode with Python `cp037` |

## Next tests

- Run the full skeleton end to end, including an `LU` failure and a syntax error.
- Run a non-RACF module (JES2 or DB2 commands) with `PROFILE MSGID` to decide
  whether it can go in every template.
- Map `TSO LU` codes (4 for not found, 8 for invalid userid) in `engine/code.csv`.
