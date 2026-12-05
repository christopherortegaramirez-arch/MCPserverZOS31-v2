"""
================================================================================
MCP z/OS BRIDGE v2 - DOCSTRINGS/LOADER.PY
================================================================================
Responsibility: Reads the English YAML tool catalog (one file per module) and
registers in FastMCP only the tools allowed by MCP_MODULES, MCP_MAX_RISK and
MCP_DEV_TOOLS. Any inconsistency fails fast at startup.
================================================================================
"""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import yaml
from fastmcp import FastMCP
from fastmcp.tools.function_tool import FunctionTool

from engine.contract import CatalogError

MODULES_DIR = Path(__file__).resolve().parent.parent / "modules"
RISK_ORDER = {"green": 0, "amber": 1, "red": 2}
PARAM_TYPES = {"string", "integer", "number", "boolean"}
MODULE_NAME = re.compile(r"^[a-z][a-z0-9_]*$")

MODULE_KEYS = {"module", "description", "tools"}
MODULE_OPTIONAL = {"rexcode", "transport"}
TRANSPORTS = {"rexx", "ddf", "ssh"}
DEFAULT_TRANSPORT = "rexx"
REXCODE = re.compile(r"[A-Z]{3}")
REXNAME = re.compile(r"[A-Z]{5}[0-9]{3}")
TOOL_REQUIRED = {"name", "risk", "description", "parameters"}
TOOL_OPTIONAL = {"dev_tool", "rexname", "when_to_use", "when_not_to_use", "returns", "errors", "example"}
PARAM_REQUIRED = {"name", "type", "required", "description"}
PARAM_OPTIONAL = {"default"}


@dataclass(frozen=True)
class ParamSpec:
    name: str
    type: str
    required: bool
    default: Any
    description: str


@dataclass(frozen=True)
class ToolSpec:
    module: str
    name: str
    risk: str
    dev_tool: bool
    description: str
    parameters: tuple[ParamSpec, ...]


def _check_keys(raw: Any, required: set[str], optional: set[str], where: str) -> None:
    if not isinstance(raw, dict):
        raise CatalogError(f"{where}: expected a mapping")
    missing = required - raw.keys()
    if missing:
        raise CatalogError(f"{where}: missing keys {sorted(missing)}")
    unknown = raw.keys() - required - optional
    if unknown:
        raise CatalogError(f"{where}: unknown keys {sorted(unknown)}")


def _text(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(f"{where}: must be a non-empty string")
    return value.strip()


def _text_list(raw: dict, key: str, where: str) -> list[str]:
    items = raw.get(key, [])
    if not isinstance(items, list) or not all(isinstance(i, str) and i.strip() for i in items):
        raise CatalogError(f"{where}: '{key}' must be a list of non-empty strings")
    return [i.strip() for i in items]


def _parse_param(raw: Any, where: str) -> ParamSpec:
    _check_keys(raw, PARAM_REQUIRED, PARAM_OPTIONAL, where)
    if raw["type"] not in PARAM_TYPES:
        raise CatalogError(f"{where}: type must be one of {sorted(PARAM_TYPES)}")
    if not isinstance(raw["required"], bool):
        raise CatalogError(f"{where}: 'required' must be true or false")
    if raw["required"] == ("default" in raw):
        raise CatalogError(f"{where}: 'default' is only allowed on optional parameters")
    return ParamSpec(
        name=_text(raw["name"], f"{where}.name"),
        type=raw["type"],
        required=raw["required"],
        default=raw.get("default"),
        description=_text(raw["description"], f"{where}.description"),
    )


def _render(raw: dict, where: str) -> str:
    """Builds the tool description sent to the agent from the YAML sections."""
    parts = [_text(raw["description"], f"{where}.description")]
    for title, key in (("When to use:", "when_to_use"), ("When not to use:", "when_not_to_use")):
        items = _text_list(raw, key, where)
        if items:
            parts.append(title + "\n" + "\n".join(f"- {item}" for item in items))
    if "returns" in raw:
        parts.append("Returns:\n" + _text(raw["returns"], f"{where}.returns"))
    errors = raw.get("errors", {})
    if not isinstance(errors, dict):
        raise CatalogError(f"{where}: 'errors' must be a mapping of code to meaning")
    if errors:
        lines = [f"- {str(code).upper()}: {_text(msg, f'{where}.errors.{code}')}" for code, msg in errors.items()]
        parts.append("Errors:\n" + "\n".join(lines))
    if "example" in raw:
        parts.append("Example:\n" + _text(raw["example"], f"{where}.example"))
    return "\n\n".join(parts)


def _parse_tool(raw: Any, module: str, file_name: str) -> ToolSpec:
    hint = raw.get("name", "?") if isinstance(raw, dict) else "?"
    where = f"{file_name}:{hint}"
    _check_keys(raw, TOOL_REQUIRED, TOOL_OPTIONAL, where)

    name = _text(raw["name"], f"{where}.name")
    if not name.startswith(f"{module}_"):
        raise CatalogError(f"{where}: tool name must start with '{module}_'")
    if raw["risk"] not in RISK_ORDER:
        raise CatalogError(f"{where}: risk must be one of {sorted(RISK_ORDER)}")
    dev_tool = raw.get("dev_tool", False)
    if not isinstance(dev_tool, bool):
        raise CatalogError(f"{where}: 'dev_tool' must be true or false")
    if "rexname" in raw:
        if not REXNAME.fullmatch(str(raw["rexname"])):
            raise CatalogError(f"{where}: rexname must match MMMTTVVV (^[A-Z]{{5}}[0-9]{{3}}$)")
    elif not dev_tool:
        raise CatalogError(f"{where}: rexname is required unless dev_tool is true")
    if not isinstance(raw["parameters"], list):
        raise CatalogError(f"{where}: 'parameters' must be a list")

    params = tuple(
        _parse_param(p, f"{where}.parameters[{i}]") for i, p in enumerate(raw["parameters"])
    )
    param_names = [p.name for p in params]
    if len(set(param_names)) != len(param_names):
        raise CatalogError(f"{where}: duplicate parameter names")

    return ToolSpec(
        module=module,
        name=name,
        risk=raw["risk"],
        dev_tool=dev_tool,
        description=_render(raw, where),
        parameters=params,
    )


def _parse_file(path: Path, module: str) -> list[ToolSpec]:
    if not path.is_file():
        raise CatalogError(f"{path}: catalog file not found for module '{module}'")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise CatalogError(f"{path.name}: invalid YAML: {exc}") from exc

    _check_keys(data, MODULE_KEYS, MODULE_OPTIONAL, path.name)
    if data["module"] != module:
        raise CatalogError(f"{path.name}: declares module '{data['module']}', expected '{module}'")
    _text(data["description"], f"{path.name}.description")
    if not isinstance(data["tools"], list) or not data["tools"]:
        raise CatalogError(f"{path.name}: 'tools' must be a non-empty list")

    specs = [_parse_tool(raw, module, path.name) for raw in data["tools"]]
    names = [s.name for s in specs]
    if len(set(names)) != len(names):
        raise CatalogError(f"{path.name}: duplicate tool names")
    transport = str(data.get("transport", DEFAULT_TRANSPORT))
    if transport not in TRANSPORTS:
        raise CatalogError(f"{path.name}: transport must be one of {', '.join(sorted(TRANSPORTS))}")
    if transport == "rexx" and "rexcode" not in data:
        raise CatalogError(f"{path.name}: rexcode is required when transport is rexx")
    for raw in data["tools"]:
        if transport != "rexx" and "rexname" in raw:
            raise CatalogError(f"{path.name}:{raw['name']}: rexname requires transport rexx")
    if "rexcode" in data:
        rexcode = str(data["rexcode"])
        if not REXCODE.fullmatch(rexcode):
            raise CatalogError(f"{path.name}: rexcode must be three uppercase letters")
        for raw in data["tools"]:
            if "rexname" in raw and not str(raw["rexname"]).startswith(rexcode):
                raise CatalogError(f"{path.name}:{raw['name']}: rexname must start with rexcode '{rexcode}'")
    return specs


def load_module_specs(modules: list[str], directory: Path = MODULES_DIR) -> dict[str, list[ToolSpec]]:
    """Loads and validates the YAML catalog of the active modules only (modules/<name>/<name>.yaml)."""
    result: dict[str, list[ToolSpec]] = {}
    for module in modules:
        if not MODULE_NAME.match(module):
            raise CatalogError(f"invalid module name '{module}' in MCP_MODULES")
        result[module] = _parse_file(directory / module / f"{module}.yaml", module)
    return result


def build_tool(spec: ToolSpec, fn: Callable[..., Any]) -> FunctionTool:
    """Checks the YAML against the Python signature and builds the FastMCP tool."""
    signature = inspect.signature(fn)
    declared = {p.name for p in spec.parameters}
    actual = set(signature.parameters)
    if declared != actual:
        raise CatalogError(
            f"{spec.name}: YAML parameters {sorted(declared)} do not match "
            f"function parameters {sorted(actual)}"
        )
    for param in spec.parameters:
        py_default = signature.parameters[param.name].default
        is_required = py_default is inspect.Parameter.empty
        if param.required != is_required:
            raise CatalogError(f"{spec.name}.{param.name}: 'required' disagrees with the Python signature")
        if not param.required and py_default != param.default:
            raise CatalogError(f"{spec.name}.{param.name}: 'default' disagrees with the Python signature")

    tool = FunctionTool.from_function(fn, name=spec.name, description=spec.description)
    for param in spec.parameters:
        tool.parameters["properties"][param.name]["description"] = param.description
    return tool


def is_allowed(spec: ToolSpec, max_risk: str, dev_tools_enabled: bool) -> bool:
    if spec.dev_tool and not dev_tools_enabled:
        return False
    return RISK_ORDER[spec.risk] <= RISK_ORDER[max_risk]


def register_module_tools(
    mcp: FastMCP,
    specs: list[ToolSpec],
    implementations: Mapping[str, Callable[..., Any]],
    max_risk: str,
    dev_tools_enabled: bool,
) -> list[str]:
    """Validates every YAML entry of a module and registers the allowed ones."""
    declared = {s.name for s in specs}
    missing = declared - implementations.keys()
    if missing:
        raise CatalogError(f"no implementation for YAML tools {sorted(missing)}")
    extra = implementations.keys() - declared
    if extra:
        raise CatalogError(f"implementations without YAML entry {sorted(extra)}")

    registered: list[str] = []
    for spec in specs:
        tool = build_tool(spec, implementations[spec.name])
        if is_allowed(spec, max_risk, dev_tools_enabled):
            mcp.add_tool(tool)
            registered.append(spec.name)
    return registered
