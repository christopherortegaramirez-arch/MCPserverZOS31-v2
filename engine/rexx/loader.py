"""Renders REXX scripts from the shared header and footer and one body per tool."""

import re
from functools import lru_cache
from pathlib import Path

TEMPLATES_DIR = Path(__file__).with_name("templates")
DIAG_KEYWORD = "MCP_TEST"
MSG_KEYWORD = "MCP_MSG"
HEADER_NAME = "_header.rexx"
FOOTER_NAME = "_footer.rexx"

_PLACEHOLDER = re.compile(r"\{\{([A-Z_][A-Z0-9_]*)\}\}")
_LEFTOVER = re.compile(r"\{\{|\}\}")
_CONSTANT_PATTERNS = {
    "REXNAME": re.compile(r"[A-Z]{5}[0-9]{3}"),
    "DIAG_KEYWORD": re.compile(r"[A-Z][A-Z0-9_]{2,15}"),
    "MSG_KEYWORD": re.compile(r"[A-Z][A-Z0-9_]{2,15}"),
    "USERID": re.compile(r"[A-Z][A-Z0-9#@$]{0,7}"),
    "JOB_NAME": re.compile(r"[A-Z0-9$#@*]{0,8}"),
    "JOB_ID": re.compile(r"[A-Z0-9$#@*]{0,8}"),
    "OWNER": re.compile(r"[A-Z0-9$#@*]{0,8}"),
    "SYSTEM_NAME": re.compile(r"[A-Z0-9$#@*]{0,8}"),
    "QUEUE": re.compile(r"ST|DA"),
    "LIMIT": re.compile(r"[1-9][0-9]{0,8}"),
}


class TemplateError(ValueError):
    """Raised when a template is missing, a placeholder is unresolved or a value is invalid."""


@lru_cache(maxsize=None)
def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise TemplateError(f"template not found: {path.name}") from exc


def _validate(name: str, value: str) -> None:
    pattern = _CONSTANT_PATTERNS.get(name)
    if pattern is None:
        raise TemplateError(f"unknown constant: {name}")
    if not pattern.fullmatch(value):
        raise TemplateError(f"invalid value for {name}: {value!r}")


def render_template(rexname: str, **constants: str) -> str:
    """Return header + body + footer for `rexname`, with placeholders replaced.

    REXNAME, DIAG_KEYWORD and MSG_KEYWORD are supplied by the loader; any other
    constant must be used by the body and pass its strict pattern.
    """
    values = {"REXNAME": rexname, "DIAG_KEYWORD": DIAG_KEYWORD, "MSG_KEYWORD": MSG_KEYWORD,
              **constants}
    for name, value in values.items():
        _validate(name, value)

    parts = [_read(TEMPLATES_DIR / HEADER_NAME), _read(TEMPLATES_DIR / f"{rexname}.rexx"),
             _read(TEMPLATES_DIR / FOOTER_NAME)]
    template = "".join(part if part.endswith("\n") else part + "\n" for part in parts)

    used = set(_PLACEHOLDER.findall(template))
    missing = used - set(values)
    if missing:
        raise TemplateError(f"no value for placeholders: {sorted(missing)}")
    unused = set(constants) - used
    if unused:
        raise TemplateError(f"constants not used by the template: {sorted(unused)}")

    rendered = _PLACEHOLDER.sub(lambda match: values[match.group(1)], template)
    if _LEFTOVER.search(rendered):
        raise TemplateError("unresolved placeholder left in rendered script")
    return rendered
