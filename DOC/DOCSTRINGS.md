# Tool catalog (`modules/`)

Each module lives in its own folder under `modules/`. The YAML catalog
`modules/<module>/<module>.yaml` is the source of truth for the module's tools:
name, risk level and the text the AI agent reads. `docstrings/loader.py` validates
them and `server.py` registers the allowed tools in FastMCP.

## Layout

- One folder per module: `modules/<module>/` with `<module>.py` (implementation)
  and `<module>.yaml` (catalog), for example `modules/uss/uss.yaml`.
- Only the modules listed in `MCP_MODULES` are loaded.

## Tool entry

```yaml
module: racf
rexcode: RAC                        # required when transport is rexx (default)
transport: rexx                     # rexx | ddf | ssh (ssh: dev_tool entries only)
description: RACF security administration.
tools:
  - name: racf_describe_user        # mandatory prefix: <module>_
    risk: green                     # green | amber | red
    rexname: RACDU000               # MMMTTVVV, required unless dev_tool: true (see TOOL_STANDARD.md)
    description: Describes a RACF userid using LISTUSER. Read-only.
    when_to_use:                    # optional
      - Before modifying a userid.
    when_not_to_use:                # optional
      - To search several profiles: use racf_search_profiles.
    parameters:
      - name: user_id
        type: string                # string | integer | number | boolean
        required: true
        description: RACF userid, 1 to 8 characters.
      - name: include_omvs
        type: boolean
        required: false
        default: true               # mandatory only for optional parameters
        description: Adds the OMVS segment.
    returns: User attributes and connected groups.   # optional
    errors:                         # optional, codes resolved from engine/code.csv
      not_found: The userid does not exist.
    example: racf_describe_user(user_id="USER01")    # optional
```

`dev_tool: true` marks diagnostic tools; they register only when `MCP_DEV_TOOLS=true`.

## Validation at startup

The loader raises `CatalogError` and the server does not start when:

- a required key is missing or an unknown key is present;
- `risk` is not `green`, `amber` or `red`;
- `rexname` is missing on a business tool, or does not match `MMMTTVVV` (`^[A-Z]{5}[0-9]{3}$`);
- a tool name does not start with `<module>_`;
- YAML parameters differ from the Python function signature (names, required flag or default);
- a YAML tool has no implementation, or an implementation has no YAML entry.

The agent-facing description is rendered from `description`, `when_to_use`,
`when_not_to_use`, `returns`, `errors` and `example`, in that order.
