"""
================================================================================
MCP z/OS BRIDGE v2 - SERVER.PY
================================================================================
Responsibility: FastMCP facade. Loads the YAML catalog of the active modules
(MCP_MODULES), registers only the tools allowed by MCP_MAX_RISK and
MCP_DEV_TOOLS, and serves them over STDIO.

Module implementations are added to IMPLEMENTATIONS as each module migrates.
stdout is reserved for the MCP transport: all logs go to stderr and the audit file.
================================================================================
"""

import atexit
from typing import Callable

from fastmcp import FastMCP

from audit import audit_event, init_audit
from config import settings
from daemon import daemon
from docstrings.loader import load_module_specs, register_module_tools
from modules.jes2.jes2 import list_jobs as jes2_list_jobs
from modules.uss.uss import run_command as uss_run_command
from modules.uss.uss import run_rexx_template as uss_run_rexx_template

IMPLEMENTATIONS: dict[str, dict[str, Callable]] = {
    "jes2": {"jes2_list_jobs": jes2_list_jobs},
    "uss": {"uss_run_command": uss_run_command, "uss_run_rexx_template": uss_run_rexx_template},
}

mcp = FastMCP(name="MCP z/OS Bridge v2")


def main() -> None:
    logger = init_audit()
    specs = load_module_specs(settings.modules)

    registered: dict[str, list[str]] = {}
    for module, module_specs in specs.items():
        registered[module] = register_module_tools(
            mcp,
            module_specs,
            IMPLEMENTATIONS.get(module, {}),
            settings.mcp_max_risk,
            settings.mcp_dev_tools,
        )

    total = sum(len(names) for names in registered.values())
    logger.info("Registered %d tools: %s", total, registered)
    audit_event(
        action="SERVER_START",
        user=settings.ssh_user,
        details=f"modules={settings.modules} max_risk={settings.mcp_max_risk} tools={total}",
    )

    atexit.register(daemon.close)
    daemon.warm_up()
    mcp.run()


if __name__ == "__main__":
    main()
