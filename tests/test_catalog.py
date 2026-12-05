import asyncio
import tempfile
import unittest
from pathlib import Path
from textwrap import dedent

from fastmcp import FastMCP

from docstrings.loader import build_tool, load_module_specs, register_module_tools
from engine.contract import CatalogError

CATALOG = dedent("""\
    module: demo
    rexcode: DEM
    description: Demo module for loader tests.
    tools:
      - name: demo_read
        rexname: DEMOR000
        risk: green
        description: Reads a demo item.
        when_to_use:
          - Checking an item before changing it.
        parameters:
          - name: item
            type: string
            required: true
            description: Item name.
          - name: verbose
            type: boolean
            required: false
            default: false
            description: Adds detail.
        returns: The item data.
        errors:
          not_found: The item does not exist.
        example: demo_read(item="A")
      - name: demo_purge
        rexname: DEMOR001
        risk: red
        dev_tool: true
        description: Purges a demo item.
        parameters:
          - name: item
            type: string
            required: true
            description: Item name.
    """)


def read_item(item: str, verbose: bool = False) -> dict:
    return {}


def purge_item(item: str) -> dict:
    return {}


def _load(text: str) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "demo").mkdir()
        (Path(tmp) / "demo" / "demo.yaml").write_text(text, encoding="utf-8")
        return load_module_specs(["demo"], Path(tmp))["demo"]


class CatalogLoaderTests(unittest.TestCase):
    def test_valid_catalog_renders_description_and_parameter_descriptions(self):
        read, _ = _load(CATALOG)
        self.assertIn("When to use:", read.description)
        self.assertIn("NOT_FOUND: The item does not exist.", read.description)

        tool = build_tool(read, read_item)
        self.assertEqual(tool.parameters["properties"]["item"]["description"], "Item name.")

    def test_missing_key_fails_fast(self):
        broken = CATALOG.replace("    risk: green\n", "")
        with self.assertRaisesRegex(CatalogError, "missing keys \\['risk'\\]"):
            _load(broken)

    def test_invalid_risk_fails_fast(self):
        with self.assertRaisesRegex(CatalogError, "risk must be one of"):
            _load(CATALOG.replace("risk: green", "risk: pink"))

    def test_tool_name_without_module_prefix_fails(self):
        with self.assertRaisesRegex(CatalogError, "must start with 'demo_'"):
            _load(CATALOG.replace("name: demo_read", "name: read"))

    def test_rexname_must_start_with_module_rexcode(self):
        with self.assertRaisesRegex(CatalogError, "rexname must start with rexcode 'RAC'"):
            _load(CATALOG.replace("rexcode: DEM", "rexcode: RAC"))
        self.assertEqual(len(_load(CATALOG)), 2)

    def test_transport_rexx_requires_rexcode(self):
        with self.assertRaisesRegex(CatalogError, "rexcode is required when transport is rexx"):
            _load(CATALOG.replace("rexcode: DEM\n", ""))

    def test_transport_ssh_accepts_dev_tools_without_rexcode(self):
        ssh_only = dedent("""\
            module: demo
            transport: ssh
            description: Demo SSH module.
            tools:
              - name: demo_run
                risk: red
                dev_tool: true
                description: Runs a demo command.
                parameters: []
            """)
        self.assertEqual(len(_load(ssh_only)), 1)
        with self.assertRaisesRegex(CatalogError, "rexname requires transport rexx"):
            _load(ssh_only.replace("    dev_tool: true\n", "    rexname: DEMOR000\n"))

    def test_rexname_is_required_only_for_business_tools(self):
        without_rexname = CATALOG.replace("    rexname: DEMOR001\n", "")
        self.assertEqual(len(_load(without_rexname)), 2)
        with self.assertRaisesRegex(CatalogError, "rexname is required unless dev_tool is true"):
            _load(CATALOG.replace("    rexname: DEMOR000\n", ""))

    def test_yaml_signature_mismatch_fails(self):
        read, _ = _load(CATALOG)
        with self.assertRaisesRegex(CatalogError, "do not match"):
            build_tool(read, purge_item)


class RegistrationFilterTests(unittest.TestCase):
    def _names(self, mcp: FastMCP) -> list[str]:
        return sorted(tool.name for tool in asyncio.run(mcp.list_tools()))

    def test_risk_ceiling_and_dev_tools_gate_registration(self):
        specs = _load(CATALOG)
        implementations = {"demo_read": read_item, "demo_purge": purge_item}

        mcp = FastMCP(name="test")
        registered = register_module_tools(mcp, specs, implementations, "amber", False)
        self.assertEqual(registered, ["demo_read"])
        self.assertEqual(self._names(mcp), ["demo_read"])

        mcp = FastMCP(name="test")
        register_module_tools(mcp, specs, implementations, "red", True)
        self.assertEqual(self._names(mcp), ["demo_purge", "demo_read"])

    def test_missing_implementation_fails_fast(self):
        specs = _load(CATALOG)
        with self.assertRaisesRegex(CatalogError, "no implementation for YAML tools"):
            register_module_tools(FastMCP(name="test"), specs, {"demo_read": read_item}, "red", True)


if __name__ == "__main__":
    unittest.main()
