# REXX template actor (design)

Status: loader implemented in `engine/rexx/` (`render_template`, header and footer
templates, unit tests). No tool bodies yet. The diagnostic keyword is provisional
(`MCP_TEST`, in `engine/rexx/loader.py`) until it is confirmed.

## Decisions (closed 2026-12-04)

- **Location:** `engine/rexx/`. Helpers shared by several modules go in `engine/`
  (`DOC/standards/MODULE_STANDARD.md`, lines 30-31).
- **Body and naming:** one body template per tool, named by its full `rexname`
  (`RACDU000.rexx`). Tools in the same module have different bodies. Header and footer
  are common. Old versions are kept so that a rollback is possible.
- **Composition:** each script is `_header.rexx` + `<REXNAME>.rexx` + `_footer.rexx`,
  concatenated by the loader at render time. There is no `_common.rexx`.
- **Module and tool codes:** the module code is always 3 letters (`PEPEJUAN` is
  `PEP`). The tool code is 2 letters. `pref = substr(rexname,1,5)` is the tool
  identifier (`RACDU`), so message codes are per tool.
- **Message code:** `<PREF><SEVERITY><NN>`, 8 characters in total, for example
  `RACDUE01`.
  - `SEVERITY`: `I` informational, `W` warning, `E` error. More letters may be added.
  - `NN`: two digits, still to be defined.
- **Several messages per tool:** a body may call `addMcpMsg` as many times as needed.
  `finish` writes one protocol line per message.
- **Runtime values:** they may be substituted into the body as placeholders, for
  example `tso lu {{USERID}}`, but only after strict validation in Python. For a
  userid: 1-8 characters from `A-Z 0-9 # @ $`, starting with a letter. `parse arg`
  is not used for values.
- **Initialisation:** the prologue sets `mRc`, `rexname`, `pref` and `mcpMsg.0`. Each
  body initialises its own variables before its first host command.
- **Return code capture:** right after every host command, `mRc = RC`.
- **Compound tails:** never use names that collide with REXX variables (`RC`, `SIGL`,
  `MRC`, and so on). Tails such as `.code` and `.txt` are safe.
- **Tool-to-template mapping:** the `rexname` field in the tool YAML
  (`modules/<module>/<module>.yaml`) is the source of truth. For example,
  `racf_describe_user` maps to `RACDU000`. The `engine/code.csv` keys keep the public
  names (`racf`, `racf_describe_user`), and the message codes keep the REXX prefix
  (`RACDUE01`). Example csv row: `racf,racf_describe_user,RACDUE01,No privilege to query User,...`.
- **Diagnostic keyword:** `MCP_DIAG` is discarded. The new keyword is pending
  confirmation.

## Open items

- Two digits of `NN`: to be defined per tool.
- Protocol keyword of the diagnostic line (`MCP_DIAG` proposed, to be confirmed).
- Message code used by the common handlers in `_footer.rexx` (`syntax`, `novalue`).
- Mapping of `TSO LU` codes (4 and 8) into `engine/code.csv` (question 5 below).
- Packaging of `.rexx` templates with the Python package (question 4 below).
- `address TSO` before host commands: v1 uses it, the skeleton does not yet. To decide
  and test on VS01.
- `ISFCALLS`: appears in the v1 `jes2.py` example only. Not part of the v2 footer. It
  may be used in trial runs to compare how a v2 script would look.
- Tests of `PROFILE MSGID` for non-RACF modules (see Next tests).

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
      _header.rexx       prologue: header block, variable initialisation, signal on
      _footer.rexx       finish routine, addMcpMsg, syntax and novalue handlers
      RACDU000.rexx      body for tool RACDU, version 000 (older versions are kept)
      RACCU000.rexx      body for tool RACCU, version 000
```

Placement follows `DOC/standards/MODULE_STANDARD.md` (see Decisions).

## Rules for templates

1. Every rendered script starts with the header block below (the loader prepends
   `_header.rexx`). It is kept small: no author or
   date, since those go stale in generated scripts.

   ```rexx
   /* REXX ***************************************************************/
   /* NAME   : {{REXNAME}}                                               */
   /**********************************************************************/
     "PROFILE MSGID"
     mRc = 0
     rexname = "{{REXNAME}}"
     pref    = substr(rexname,1,5)
     mcpMsg.0 = 0
     signal on syntax name onSyn
     signal on novalue name onNov
     /* tool body, ends with: call finish */
   ```

   `rexname` is exactly 8 characters: `MMMTTVVV`, validated by the loader with
   `^[A-Z]{5}[0-9]{3}$`. `MMM` is the 3-letter module, `TT` the 2-letter tool and
   `VVV` the 3-digit body version (`RACDU000`). It is a constant in the header.
   The diagnostic output is the machine protocol only: no human-readable line.
   Line length: 72 characters maximum. This is an aesthetic style rule chosen by the
   author, not a technical limit, and it is checked by tests.
2. Placeholders use an explicit form `{{NAME}}`. Plain `$`, `*`, `%` and other
   REXX characters are never treated as placeholders.
3. Placeholders are used for constants known at build time (queue names, protocol
   keywords, column lists) and for runtime values such as a userid or a JOBID. Every
   runtime value is validated strictly in Python before substitution, so the
   validation rule, not the transport, is what limits injection risk. `parse arg` is
   not used for values.
4. Shared handling lives in `_header.rexx` and `_footer.rexx`, which the loader
   concatenates around each tool body. Tool templates never define `signal on ...`
   or the footer routines themselves.
5. Diagnostics go through `addMcpMsg` and `finish` only. Each message is one line:
   `say "MCP_DIAG|" || code || "|" || c2x(text)` (keyword to confirm, see Open items).
   Hex encoding is kept,
   as in v1, so that the output does not depend on the USS codepage.

## Loader API (draft)

```python
render_template(name: str, **constants: str) -> str
```

- Reads `_header.rexx`, `templates/<REXNAME>.rexx` and `_footer.rexx` once each, caches
  the text and returns `header + body + footer`.
- Replaces every `{{NAME}}` with the matching constant. Raises if a placeholder has
  no value, or if a value is passed that the template does not use.
- Raises if any `{{...}}` remains in the output.
- Validates every value with a strict pattern before substitution. Examples:
  `^[A-Z]{5}[IWE][0-9]{2}$` for message codes, `^[A-Z]$` for severities, and
  `^[A-Z][A-Z0-9#@$]{0,7}$` for userids.
- Never executes or writes anything. Writing to USS and cleanup stay in the
  existing wrapper code, which keeps the ephemeral-file rule.

## Error and diagnostic behaviour

Standard for every template (through `_footer.rexx`):

- `signal on syntax` and `signal on novalue` jump to their handlers. Each handler
  adds an `E` message with the REXX condition details (`condition("D")`) and calls
  `finish`. `signal on error` is not used (see test results).
- `finish` writes one protocol line per message, then exits with code 0.
- Every template must reach cleanup on every path, so an error never leaves other
  state active.
- Python maps each message code to the envelope error codes (`engine/code.csv`), so a
  failure is always structured, never a partial success.

## Body example (reference only, not final)

Each tool body decides which messages to emit. This is a sketch; per-tool bodies are
designed later. Notes: `addMcpMsg` takes two separate arguments (code, text),
and `finish` emits the full protocol line.

```rexx
select
  when cond1 then call addMcpMsg pref || "E01", "Error en comando 1"
  when cond2 then call addMcpMsg pref || "E02", "Error en comando 2"
  otherwise nop
end
call finish
```

## Testing (draft)

- Unit tests for the loader: missing placeholder, unused constant, leftover `{{`,
  invalid constant value, header starts with `/* REXX`.
- Golden-file tests: rendered output for each template compared with a stored
  expected file.
- REXX logic is validated on the real z/OS (Hercules) during the tracer bullet, not in
  Python tests.

## Open questions

1. Closed: see Decisions (location `engine/rexx/`).
2. Closed: header, body and footer are concatenated at render time. Templates live in
   the MCP and are never stored as members on z/OS.
3. Closed: the message code carries the tool prefix (`pref`, 5 letters), and the
   module code is 3 letters. The protocol keyword is still open (see Open items).
4. Packaging: confirm that `.rexx` templates are shipped with the Python package.
   No `pyproject.toml` or `setup.*` is present in the repository root yet.
5. Messages in `engine/code.csv`: some z/OS commands print no message on success
   or failure (for example, a TSO LU for a missing user returns RC 4 with a generic text).
   Mapping those outcomes to `code.csv` entries keyed by `(module, tool, code)`
   could make REXX diagnostics structured without relying on the raw text. To be
   analysed per tool.

## Prologue and error handling (tested on VS01 before the addMcpMsg change)

The header skeleton is rule 1. This section gives the footer (`_footer.rexx`).
`pref || "E90"` is illustrative: the numbering of common messages is still open.
Re-test on VS01 after the `addMcpMsg` change.

```rexx
onSyn:
  call addMcpMsg pref || "E90", "SYNTAX line "sigl": "condition('C')" "condition('D')
  call finish

onNov:
  call addMcpMsg pref || "E91", "NOVALUE line "sigl": "condition('D')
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
    say "MCP_DIAG|" || mcpMsg.v.code || "|" || c2x(mcpMsg.v.txt)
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
  `if mRc <> 0 then call addMcpMsg pref || "E01", "Host command failed, RC "mRc`.
- `signal on syntax` and `signal on novalue` do trigger. `sigl` gives the line.
- Body must end with `call finish`, otherwise execution falls through into `onSyn`.
- `PROFILE MSGID` is in the common header, so every template runs it. It produces
  message IDs (`ICH30001I`) for RACF, tested. For other modules it is still untested
  (see Next tests).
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
