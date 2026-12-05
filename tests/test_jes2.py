import unittest
from unittest import mock

from modules.jes2.jes2 import list_jobs


def _hex(text: str) -> str:
    return text.encode("cp037").hex().upper()


def _row(job_name, job_id, owner, status, job_class, retcode, sysname) -> str:
    fields = (job_name, job_id, owner, status, job_class, retcode, sysname)
    return "MCP_ROW|" + "|".join(_hex(value) for value in fields)


def _msg(code: str, text: str) -> str:
    return f"MCP_MSG|{code}|{_hex(text)}"


class ListJobsTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("engine.contract.settings.mcp_max_chars", 10**6)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _run(self, stdout: str = "", rc: int = 0, stderr: str = "", **kwargs):
        with mock.patch("modules.jes2.jes2.execute_rexx", return_value=(rc, stdout, stderr)) as execute:
            env = list_jobs(**kwargs)
        return env, execute

    def test_invalid_job_name_is_rejected_without_calling_z_os(self):
        env, execute = self._run(job_name="KH$*!")
        self.assertEqual((env["status"], env["code"]), ("error", "INVALID_INPUT"))
        execute.assert_not_called()

    def test_queue_other_than_st_or_da_is_rejected(self):
        env, execute = self._run(queue="O")
        self.assertEqual((env["status"], env["code"]), ("error", "INVALID_INPUT"))
        execute.assert_not_called()

    def test_limit_is_sent_plus_one_and_trimmed_with_truncated_flag(self):
        stdout = "\n".join(_row(f"KH0{i}00", f"JOB0000{i}", "OPCT", "AWAITING OUTPUT", "A", "CC 0000", "")
                           for i in range(3))
        env, execute = self._run(stdout=stdout, job_name="kh*", limit=2)
        script = execute.call_args.args[0]
        self.assertIn("target_job_name = \"KH*\"", script)
        self.assertIn("max_rows        = 3", script)
        self.assertEqual(env["status"], "ok")
        self.assertTrue(env["truncated"])
        self.assertEqual((env["data"]["returned"], env["data"]["matched"]), (2, 3))
        self.assertEqual(len(env["data"]["jobs"]), 2)

    def test_matched_count_from_rexx_is_reported_beyond_limit(self):
        stdout = "\n".join(_row(f"KH0{i}00", f"JOB0000{i}", "OPCT", "AWAITING OUTPUT", "A", "CC 0000", "")
                           for i in range(2)) + "\nMCP_CNT|10"
        env, _ = self._run(stdout=stdout, job_name="kh*", limit=2)
        self.assertTrue(env["truncated"])
        self.assertEqual((env["data"]["returned"], env["data"]["matched"]), (2, 10))

    def test_empty_sysname_and_retcode_become_null(self):
        stdout = _row("D1", "DUMPSRV", "", "ACTIVE", "", "", "SYS1")
        env, _ = self._run(stdout=stdout, queue="DA")
        job = env["data"]["jobs"][0]
        self.assertIsNone(job["owner"])
        self.assertIsNone(job["return_code"])
        self.assertEqual(job["system_name"], "SYS1")

    def test_no_rows_is_informational_not_an_error(self):
        env, _ = self._run(stdout="", owner="NOBODY")
        self.assertEqual((env["status"], env["code"]), ("ok", "JESLJI01"))
        self.assertEqual(env["data"]["jobs"], [])
        self.assertFalse(env["truncated"])

    def test_warning_goes_to_data_warnings(self):
        stdout = _msg("JESLJW01", "The query returned no rows; check the filters.")
        env, _ = self._run(stdout=stdout, queue="DA", system_name="VX01")
        self.assertEqual(env["status"], "ok")
        self.assertEqual(env["data"]["warnings"][0]["code"], "JESLJW01")

    def test_system_name_in_queue_st_is_rejected_without_calling_z_os(self):
        env, execute = self._run(queue="ST", system_name="VS01")
        self.assertEqual((env["status"], env["code"]), ("error", "INVALID_INPUT"))
        execute.assert_not_called()

    def test_rexx_error_maps_to_error_envelope(self):
        env, _ = self._run(stdout=_msg("JESLJE02", "ISFEXEC RC 8: queue not available"))
        self.assertEqual((env["status"], env["code"]), ("error", "JESLJE02"))
        self.assertIn("ISFEXEC RC 8", env["message"])

    def test_malformed_rexx_output_is_internal_error_not_invalid_input(self):
        env, _ = self._run(stdout="MCP_CNT|abc")
        self.assertEqual((env["status"], env["code"]), ("error", "INTERNAL_ERROR"))
        self.assertIn("MCP_CNT|abc", env["message"])

    def test_rexx_crash_without_mcp_error_exposes_native_code_and_raw_output(self):
        stderr = "IRX0043I Error running JESLJ001, line 30: Routine not found"
        env, _ = self._run(rc=8, stderr=stderr)
        self.assertEqual((env["status"], env["code"], env["zos_code"]), ("error", "INTERNAL_ERROR", "IRX0043I"))
        self.assertIn(stderr, env["message"])


if __name__ == "__main__":
    unittest.main()
