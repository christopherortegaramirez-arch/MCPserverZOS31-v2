# MCP ZOS v2 — Mandatory Architecture Rules

These rules apply to every change in the v2 repository.

## 1. Legacy reference (read-only)

- `_ref_v1/` is a READ-ONLY symlink to v1.
- NEVER modify anything inside `_ref_v1/`.
- NEVER scan `_ref_v1/` recursively.
- Only read the specific file requested when migrating a component.

## 2. Language

- All public MCP surfaces must be strictly in English: tool names, parameters, JSON envelope keys, YAML docstrings, and technical documentation.
- Code comments, docstrings, and commit messages are in English.

## 3. Tool naming

- Every tool name must use a mandatory module prefix, for example `racf_`, `jes_`, `db2_`, `tws_`, `ds_`.

## 4. Stateless architecture

- NO `prepare_*` tools.
- NO `confirm_*` tools.
- NO `approval_token` and NO in-memory approval stores.
- Workflow and approvals live in ServiceNow or in CLI-native prompts.

## 5. Two-layer security

- Layer 1: RACF on z/OS.
- Layer 2: risk semaphore with values `green` | `amber` | `red`, defined in each tool's YAML metadata.
- `server.py` registers only tools that match `MCP_MODULES` and `MCP_MAX_RISK`, both read from a single sectioned `.env` file.
- Hard Python validation guardrails (for example UID 0, critical userids, critical groups, critical HLQs) must always be enforced in code.

## 6. Universal JSON envelope

- The envelope is built exclusively through `engine/contract.py`.
- Fixed keys: `module`, `tool`, `status` (`ok` | `not_found` | `error`), `code`, `zos_code`, `message`, `truncated`, `data` (always a dict).
- Never camouflage native z/OS error codes; put them in `zos_code`.
- Resolve error hints from a single `errors.csv`.

## 7. Diagnostic tools

- Diagnostic and development tools (for example raw USS command execution) stay outside the contract.
- They are registered only when `MCP_DEV_TOOLS=true`.

## 8. Testing

- Every tool must pass a parametrized contract test that validates the envelope.
