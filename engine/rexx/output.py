"""Parses the stdout of a rendered REXX script: MCP_ROW rows and MCP_MSG messages.

Input is the script stdout without the leading RC line. Field values are hex-encoded EBCDIC
(the REXX side uses c2x). Message codes are `<pref><level><nn>`, where pref is the first five
characters of the REXX name (for example JESLJE03: error, JESLJW05: warning, JESLJI01: info).
"""

import re
from dataclasses import dataclass, field
from typing import Iterable, Optional

from engine.rexx.loader import MSG_KEYWORD

ROW_KEYWORD = "MCP_ROW"
COUNT_KEYWORD = "MCP_CNT"
PREFIX_LENGTH = 5
ZOS_ENCODING = "cp037"  # stdlib EBCDIC; equals IBM-1047 for letters and digits, differs only in [ ] ^ and the not sign
LEVELS = {"E": "error", "W": "warning", "I": "info"}
NATIVE_CODE = re.compile(r"\b[A-Z]{3,4}\d{3,4}[A-Z]?\b")
MAX_LINE_CHARS = 300


class RexxOutputError(Exception):
    """Internal failure: the REXX stdout is malformed. It is not the caller's fault, so it is not a ValueError."""


@dataclass(frozen=True)
class RexxMessage:
    level: str
    code: str
    text: str


@dataclass
class RexxOutput:
    rows: list[tuple[str, ...]] = field(default_factory=list)
    messages: list[RexxMessage] = field(default_factory=list)
    matched: Optional[int] = None


def find_native_code(texts: Iterable[str]) -> Optional[str]:
    """Returns the first native z/OS message code (for example IRX0043I) in the given texts, or None."""
    for text in texts:
        for line in text.splitlines():
            match = NATIVE_CODE.search(line)
            if match:
                return match.group(0)
    return None


def _decode(hex_text: str) -> str:
    return bytes.fromhex(hex_text).decode(ZOS_ENCODING)


def _parse_line(line: str, result: RexxOutput) -> None:
    if line.startswith(f"{ROW_KEYWORD}|"):
        result.rows.append(tuple(_decode(value) for value in line.split("|")[1:]))
    elif line.startswith(f"{COUNT_KEYWORD}|"):
        result.matched = int(line.split("|", 1)[1])
    elif line.startswith(f"{MSG_KEYWORD}|"):
        _, code, hex_text = line.split("|", 2)
        level = LEVELS.get(code[PREFIX_LENGTH:PREFIX_LENGTH + 1])
        if level is None:
            raise ValueError(f"unknown message level in code {code!r}")
        result.messages.append(RexxMessage(level, code, _decode(hex_text)))


def parse_output(stdout: str) -> RexxOutput:
    result = RexxOutput()
    for line in stdout.splitlines():
        try:
            _parse_line(line, result)
        except (ValueError, UnicodeDecodeError) as err:
            raise RexxOutputError(
                f"unparseable REXX output line {line[:MAX_LINE_CHARS]!r}: {err}"
            ) from err
    return result
