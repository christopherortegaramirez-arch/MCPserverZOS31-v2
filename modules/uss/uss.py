"""
================================================================================
MCP z/OS BRIDGE v2 - MODULES/USS/USS.PY
================================================================================
Responsibility: raw command execution in the z/OS UNIX System Services shell.
Diagnostic dev tool: outside the envelope contract, returns plain text.
Auditing is done by daemon.execute.
================================================================================
"""

import json
import re
import shlex
from pathlib import Path

from daemon import daemon
from engine.rexx.loader import DIAG_KEYWORD, MSG_KEYWORD, TEMPLATES_DIR
from engine.rexx.runner import execute_rexx

REXNAME_PATTERN = re.compile(r"[A-Z]{5}[0-9]{3}")
PLACEHOLDER = re.compile(r"\{\{([A-Z_][A-Z0-9_]*)\}\}")


def _format_result(rc: int, stdout: str, stderr: str) -> str:
    parts = [f"RC={rc}", stdout.rstrip("\n")]
    if stderr.strip():
        parts += ["--- stderr ---", stderr.rstrip("\n")]
    return "\n".join(part for part in parts if part)


def run_command(command: str) -> str:
    if not command or not command.strip():
        return "[ERROR]: command must not be empty."

    try:
        rc, stdout, stderr = daemon.execute(command)
    except Exception as exc:
        return f"[INFRA ERROR]: {exc}"

    return _format_result(rc, stdout, stderr)


def _render_script(template: str, values: dict[str, str]) -> str:
    parts = [(TEMPLATES_DIR / name).read_text(encoding="utf-8")
             for name in ("_header.rexx", f"{template}.rexx", "_footer.rexx")]
    script = "".join(part if part.endswith("\n") else part + "\n" for part in parts)
    values = {"REXNAME": template, "DIAG_KEYWORD": DIAG_KEYWORD, "MSG_KEYWORD": MSG_KEYWORD, **values}
    missing = sorted(set(PLACEHOLDER.findall(script)) - values.keys())
    if missing:
        raise ValueError(f"no value for placeholders: {missing}")
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], script)


def run_rexx_template(template: str, substitutions: str = "{}", args: str = "") -> str:
    """Renders header + engine/rexx/templates/<template>.rexx + footer, uploads it to a temporary file and runs it.

    `substitutions` is a JSON object of placeholder -> value; `args` is a shell-style list passed to the script.
    """
    if not REXNAME_PATTERN.fullmatch(template):
        return "[ERROR]: template must be a REXX name MMMTTVVV, for example JESLJ000."
    try:
        values = json.loads(substitutions or "{}")
    except ValueError as exc:
        return f"[ERROR]: substitutions must be a JSON object: {exc}"
    if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
        return "[ERROR]: substitutions must be a JSON object of strings."
    try:
        arg_list = shlex.split(args)
    except ValueError as exc:
        return f"[ERROR]: args could not be parsed: {exc}"

    try:
        script = _render_script(template, values)
    except FileNotFoundError as exc:
        return f"[ERROR]: template not found: {Path(exc.filename).name}"
    except ValueError as exc:
        return f"[ERROR]: {exc}"

    try:
        rc, stdout, stderr = execute_rexx(script, tuple(arg_list))
    except Exception as exc:
        return f"[INFRA ERROR]: {exc}"
    return _format_result(rc, stdout, stderr)
