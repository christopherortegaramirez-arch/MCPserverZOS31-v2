import unittest
from unittest import mock

from fastmcp import FastMCP

from docstrings.loader import load_module_specs, register_module_tools
from modules.uss import uss as uss_module
from server import IMPLEMENTATIONS


class RunCommandTests(unittest.TestCase):
    def test_empty_command_is_rejected_without_calling_daemon(self):
        with mock.patch.object(uss_module.daemon, "execute") as execute:
            self.assertEqual(uss_module.run_command("   "), "[ERROR]: command must not be empty.")
        execute.assert_not_called()

    def test_output_starts_with_rc_and_appends_stderr_section(self):
        with mock.patch.object(uss_module.daemon, "execute", return_value=(2, "out line\n", "bad thing\n")):
            text = uss_module.run_command("ls /nope")
        self.assertEqual(text, "RC=2\nout line\n--- stderr ---\nbad thing")

    def test_infrastructure_failure_is_returned_as_text(self):
        with mock.patch.object(uss_module.daemon, "execute", side_effect=ConnectionError("link down")):
            self.assertEqual(uss_module.run_command("id"), "[INFRA ERROR]: link down")


class RealCatalogTests(unittest.TestCase):
    def _register(self, max_risk: str, dev_tools: bool) -> list[str]:
        specs = load_module_specs(["uss"])
        return register_module_tools(FastMCP(name="test"), specs["uss"], IMPLEMENTATIONS["uss"], max_risk, dev_tools)

    def test_uss_tool_is_registered_only_when_dev_tools_are_enabled(self):
        self.assertEqual(self._register("red", True), ["uss_run_command", "uss_run_rexx_template"])
        self.assertEqual(self._register("red", False), [])

    def test_uss_tool_disappears_below_its_risk_level(self):
        self.assertEqual(self._register("amber", True), [])


class RunRexxTemplateTests(unittest.TestCase):
    def test_invalid_template_name_is_rejected_without_calling_daemon(self):
        with mock.patch.object(uss_module.daemon, "execute") as execute:
            text = uss_module.run_rexx_template("../etc")
        self.assertIn("MMMTTVVV", text)
        execute.assert_not_called()

    def test_unknown_placeholder_is_reported_without_calling_daemon(self):
        with mock.patch.object(uss_module.daemon, "execute") as execute:
            text = uss_module.run_rexx_template("JESLJ000", substitutions="{}")
        self.assertIn("no value for placeholders", text)
        execute.assert_not_called()

    def test_script_is_uploaded_substituted_run_and_removed(self):
        subs = '{"JOB_NAME": "CLEARMAN", "JOB_ID": "", "QUEUE": "ST", "OWNER": "", "SYSTEM_NAME": "", "LIMIT": "5"}'
        with mock.patch.object(uss_module.daemon, "execute", return_value=(0, "ok\n", "")) as execute:
            text = uss_module.run_rexx_template("JESLJ000", substitutions=subs, args="ST 'A B'")
        command = execute.call_args.args[0]
        self.assertEqual(text, "RC=0\nok")
        self.assertIn('target_job_name = "CLEARMAN"', command)
        self.assertNotIn("{{", command)
        self.assertIn("'A B'", command)
        self.assertIn("rm -f", command)


if __name__ == "__main__":
    unittest.main()
