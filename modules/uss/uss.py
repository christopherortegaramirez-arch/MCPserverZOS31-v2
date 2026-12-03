"""
================================================================================
MCP z/OS BRIDGE v2 - MODULES/USS/USS.PY
================================================================================
Responsibility: raw command execution in the z/OS UNIX System Services shell.
Diagnostic dev tool: outside the envelope contract, returns plain text.
Auditing is done by daemon.execute.
================================================================================
"""

from daemon import daemon


def run_command(command: str) -> str:
    if not command or not command.strip():
        return "[ERROR]: command must not be empty."

    try:
        rc, stdout, stderr = daemon.execute(command)
    except Exception as exc:
        return f"[INFRA ERROR]: {exc}"

    parts = [f"RC={rc}", stdout.rstrip("\n")]
    if stderr.strip():
        parts += ["--- stderr ---", stderr.rstrip("\n")]
    return "\n".join(part for part in parts if part)
