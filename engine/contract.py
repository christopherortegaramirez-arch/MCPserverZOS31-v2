"""Universal JSON envelope, error catalog and decorator shared by every MCP tool."""

import csv
import functools
import json
import logging
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from audit import mask_registered_secrets
from config import BASE_DIR, settings

CODES_PATH = Path(__file__).with_name("code.csv")
CATALOG_COLUMNS = ("module", "tool", "code", "description", "hint")
ENVELOPE_KEYS = ("module", "tool", "status", "code", "zos_code", "message", "truncated", "data")
VALID_STATUS = ("ok", "not_found", "error")
WILDCARD = "*"
STAGED_FORMAT = "json"

logger = logging.getLogger("mcp_zos_audit")


class CatalogError(RuntimeError):
    """Raised when code.csv is missing, lacks columns or has duplicate keys."""


@dataclass
class ContractResult:
    status: str
    code: str
    zos_code: Optional[str] = None
    message: str = ""
    truncated: bool = False
    data: dict = field(default_factory=dict)
    warnings: list[dict[str, str]] = field(default_factory=list)


def ok(data: Optional[dict] = None, code: str = "OK", message: str = "",
       truncated: bool = False, zos_code: Optional[str] = None,
       warnings: Optional[list[dict[str, str]]] = None) -> ContractResult:
    return ContractResult("ok", code, zos_code, message, truncated, data or {},
                          list(warnings or []))



def not_found(code: str = "NOT_FOUND", message: str = "", zos_code: Optional[str] = None,
              data: Optional[dict] = None) -> ContractResult:
    return ContractResult("not_found", code, zos_code, message, False, data or {})


def fail(code: str = "INTERNAL_ERROR", message: str = "", zos_code: Optional[str] = None,
         data: Optional[dict] = None) -> ContractResult:
    return ContractResult("error", code, zos_code, message, False, data or {})


def _load_catalog(path: Path) -> dict[tuple[str, str, str], dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            missing = set(CATALOG_COLUMNS) - set(reader.fieldnames or [])
            if missing:
                raise CatalogError(f"{path.name} lacks columns: {sorted(missing)}")
            catalog: dict[tuple[str, str, str], dict[str, str]] = {}
            for row in reader:
                key = (row["module"], row["tool"], row["code"])
                if key in catalog:
                    raise CatalogError(f"duplicate catalog key {key} in {path.name}")
                catalog[key] = row
    except FileNotFoundError as exc:
        raise CatalogError(f"catalog file not found: {path}") from exc
    return catalog


CATALOG = _load_catalog(CODES_PATH)


def resolve_code(module: str, tool: str, code: str) -> Optional[dict[str, str]]:
    """Cascade lookup: (module, tool, code) -> (module, *, code) -> (*, *, code)."""
    for key in ((module, tool, code), (module, WILDCARD, code), (WILDCARD, WILDCARD, code)):
        row = CATALOG.get(key)
        if row:
            return row
    return None


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _hints(module: str, tool: str, result: ContractResult) -> list[str]:
    hints: list[str] = []
    for code in (result.zos_code, result.code):
        if not code:
            continue
        row = resolve_code(module, tool, code)
        if row and row["hint"] and row["hint"] not in hints:
            hints.append(row["hint"])
    return hints


def _require_str(name: str, value: Any, allow_empty: bool = False) -> None:
    if not isinstance(value, str) or (not allow_empty and not value):
        raise ValueError(f"envelope field '{name}' must be a non-empty str, got {value!r}")


def _stage_if_large(module: str, tool: str, data: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Writes the full data to a JSON file when it exceeds MCP_MAX_CHARS.

    Scalars stay inline; lists and dicts go to the file. Returns (data, staged).
    """
    serialized = json.dumps(data, ensure_ascii=False, default=str)
    if len(serialized) <= settings.mcp_max_chars:
        return data, False

    directory = Path(settings.mcp_staging_dir)
    if not directory.is_absolute():
        directory = BASE_DIR / directory
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%y%m%d_%H%M%S")
    path = directory / f"{tool}_{stamp}.json"
    path.write_text(serialized, encoding="utf-8")

    inline = {key: value for key, value in data.items() if not isinstance(value, (list, dict))}
    staged_keys = [key for key in data if key not in inline]
    inline.update({"file": str(path), "format": STAGED_FORMAT, "fields": staged_keys})
    logger.info("%s.%s: data staged to %s (%d chars)", module, tool, path, len(serialized))
    return inline, True


def build_envelope(module: str, tool: str, result: ContractResult) -> dict[str, Any]:
    """Builds the 8-key envelope and validates every field type."""
    _require_str("module", module)
    _require_str("tool", tool)
    if result.status not in VALID_STATUS:
        raise ValueError(f"invalid status {result.status!r}")
    _require_str("code", result.code)
    if result.zos_code is not None:
        _require_str("zos_code", result.zos_code)
    _require_str("message", result.message, allow_empty=True)
    if not isinstance(result.truncated, bool):
        raise ValueError("envelope field 'truncated' must be bool")
    if not isinstance(result.data, dict):
        raise ValueError("envelope field 'data' must be dict")
    if not isinstance(result.warnings, list) or not all(
            isinstance(w, dict) and isinstance(w.get("code"), str) and isinstance(w.get("message"), str)
            for w in result.warnings):
        raise ValueError("envelope warnings must be a list of {code, message} dicts")

    parts = [_sentence(result.message)] if result.message else []
    if result.status != "ok":
        for hint in _hints(module, tool, result):
            if _sentence(hint) not in parts:
                parts.append(_sentence(hint))

    data = dict(result.data)
    if result.warnings:
        if "warnings" in data:
            raise ValueError("data already has a 'warnings' key; it is reserved for envelope warnings")
        data["warnings"] = list(result.warnings)
    data, staged = _stage_if_large(module, tool, data)

    return {
        "module": module,
        "tool": tool,
        "status": result.status,
        "code": result.code,
        "zos_code": result.zos_code,
        "message": " ".join(parts),
        "truncated": result.truncated or staged,
        "data": data,
    }


def is_envelope(value: Any) -> bool:
    return isinstance(value, dict) and tuple(value.keys()) == ENVELOPE_KEYS


def contract(module: str, tool: str) -> Callable[[Callable[..., Any]], Callable[..., dict[str, Any]]]:
    """Turns a tool's ContractResult (or an already-built envelope) into the universal envelope."""

    def decorator(func: Callable[..., Any]) -> Callable[..., dict[str, Any]]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> dict[str, Any]:
            try:
                outcome = func(*args, **kwargs)
            except ValueError as err:
                outcome = fail("INVALID_INPUT", message=str(err))
            except ConnectionError as err:
                outcome = fail("SSH_ERROR", message=str(err))
            except Exception:
                logger.error(
                    "Unhandled error in %s.%s\n%s",
                    module, tool, mask_registered_secrets(traceback.format_exc()),
                )
                outcome = fail("INTERNAL_ERROR")

            if isinstance(outcome, ContractResult):
                return build_envelope(module, tool, outcome)
            if is_envelope(outcome):
                return outcome
            raise TypeError(f"{module}.{tool} must return ContractResult or an envelope, got {type(outcome).__name__}")

        return wrapper

    return decorator
