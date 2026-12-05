import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from audit import register_secret
from docstrings.loader import load_module_specs
from engine.contract import (
    ENVELOPE_KEYS,
    VALID_STATUS,
    CatalogError,
    _load_catalog,
    build_envelope,
    contract,
    fail,
    is_envelope,
    not_found,
    ok,
)
from engine.rexx.loader import TemplateError


class EnvelopeTests(unittest.TestCase):
    def test_ok_envelope_has_exact_keys_and_defaults(self):
        env = build_envelope("racf", "racf_describe_user", ok())
        self.assertEqual(tuple(env.keys()), ENVELOPE_KEYS)
        self.assertEqual(env["status"], "ok")
        self.assertEqual(env["code"], "OK")
        self.assertIsNone(env["zos_code"])
        self.assertEqual(env["message"], "")
        self.assertIs(env["truncated"], False)
        self.assertEqual(env["data"], {})

    def test_not_found_hydrates_hint_from_cascade(self):
        env = build_envelope("jes", "jes_read_job_output",
                             not_found(message="Job JOB99999 was not found."))
        self.assertEqual(env["status"], "not_found")
        self.assertIn("Verify the identifier or list available resources first.", env["message"])

    def test_known_zos_code_uses_catalog_hint(self):
        env = build_envelope("tso", "tso_run", fail("INTERNAL_ERROR", zos_code="IKJ56500I"))
        self.assertEqual(env["zos_code"], "IKJ56500I")
        self.assertIn("STEPLIB", env["message"])

    def test_unknown_zos_code_passes_through_without_zos_hint(self):
        env = build_envelope("racf", "racf_delete_group",
                             fail("NOT_AUTHORIZED", zos_code="ZZZ9999I", message="raw text"))
        self.assertEqual(env["zos_code"], "ZZZ9999I")
        self.assertEqual(env["message"], "raw text. Check the RACF permissions of the technical user; do not retry blindly.")

    def test_ok_status_never_adds_hints(self):
        env = build_envelope("ds", "ds_read", ok(code="NOT_FOUND"))
        self.assertEqual(env["message"], "")


class WarningsEnvelopeTests(unittest.TestCase):
    def test_warnings_go_to_data_and_keep_envelope_keys(self):
        warning = {"code": "JESLJW05", "message": "Partial spool"}
        env = build_envelope("jes2", "jes2_list_jobs", ok(data={"jobs": []}, warnings=[warning]))
        self.assertEqual(tuple(env.keys()), ENVELOPE_KEYS)
        self.assertEqual(env["status"], "ok")
        self.assertEqual(env["data"], {"jobs": [], "warnings": [warning]})

    def test_caller_data_is_not_mutated(self):
        data = {"jobs": []}
        build_envelope("jes2", "jes2_list_jobs", ok(data=data, warnings=[{"code": "W", "message": "m"}]))
        self.assertEqual(data, {"jobs": []})

    def test_malformed_warning_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "warnings"):
            build_envelope("jes2", "jes2_list_jobs", ok(warnings=[{"code": "W"}]))


class StagingTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        patcher = mock.patch("engine.contract.settings")
        self.settings = patcher.start()
        self.addCleanup(patcher.stop)
        self.settings.mcp_max_chars = 50
        self.settings.mcp_staging_dir = self._tmp.name

    def test_data_over_cap_is_staged_to_json_file(self):
        rows = [{"job_name": f"KH{i:04d}"} for i in range(10)]
        env = build_envelope("jes2", "jes2_list_jobs", ok(data={"queue": "ST", "matched": 10, "jobs": rows}))
        self.assertTrue(env["truncated"])
        self.assertEqual(env["data"]["queue"], "ST")
        self.assertEqual(env["data"]["matched"], 10)
        self.assertNotIn("jobs", env["data"])
        self.assertEqual(env["data"]["format"], "json")
        self.assertEqual(env["data"]["fields"], ["jobs"])
        path = Path(env["data"]["file"])
        self.assertEqual(path.parent, Path(self._tmp.name))
        self.assertRegex(path.name, r"^jes2_list_jobs_\d{6}_\d{6}\.json$")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                         {"queue": "ST", "matched": 10, "jobs": rows})

    def test_data_under_cap_is_returned_inline(self):
        env = build_envelope("jes2", "jes2_list_jobs", ok(data={"jobs": [{"job_name": "KH0"}]}))
        self.assertFalse(env["truncated"])
        self.assertEqual(env["data"], {"jobs": [{"job_name": "KH0"}]})
        self.assertEqual(list(Path(self._tmp.name).iterdir()), [])


class DecoratorTests(unittest.TestCase):
    def test_exception_mapping(self):
        cases = [
            (ValueError("bad dsn"), "INVALID_INPUT"),
            (ConnectionError("link down"), "SSH_ERROR"),
            (RuntimeError("boom"), "INTERNAL_ERROR"),
            (TemplateError("template not found"), "INTERNAL_ERROR"),
        ]
        for exc, code in cases:
            @contract("ds", "ds_read")
            def tool(exc=exc):
                raise exc

            env = tool()
            self.assertEqual((env["status"], env["code"]), ("error", code))

    def test_unhandled_error_log_masks_registered_secret(self):
        register_secret("S3cretPwd")

        @contract("racf", "racf_probe")
        def tool():
            raise RuntimeError("login failed for password S3cretPwd")

        with self.assertLogs("mcp_zos_audit", level="ERROR") as logs:
            env = tool()
        self.assertEqual(env["code"], "INTERNAL_ERROR")
        self.assertNotIn("S3cretPwd", "\n".join(logs.output))
        self.assertIn("********", "\n".join(logs.output))

    def test_existing_envelope_is_not_wrapped_twice(self):
        envelope = build_envelope("ds", "ds_read", ok())

        @contract("ds", "ds_read")
        def tool():
            return envelope

        self.assertIs(tool(), envelope)


class CatalogTests(unittest.TestCase):
    def _write(self, text: str) -> Path:
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as handle:
            handle.write(text)
        return Path(handle.name)

    def test_duplicate_key_fails_fast(self):
        path = self._write("module,tool,code,description,hint\n*,*,OK,a,\n*,*,OK,b,\n")
        with self.assertRaises(CatalogError):
            _load_catalog(path)

    def test_missing_column_fails_fast(self):
        path = self._write("module,tool,code,description\n*,*,OK,a\n")
        with self.assertRaises(CatalogError):
            _load_catalog(path)


class CatalogContractHarness(unittest.TestCase):
    """Calls every YAML-declared tool with sample arguments and checks its envelope."""

    SAMPLES = {"string": "SAMPLE", "integer": 1, "number": 1.0, "boolean": True}

    def _problems(self, spec, fn) -> list[str]:
        args = {p.name: self.SAMPLES[p.type] for p in spec.parameters if p.required}
        args.update({p.name: p.default for p in spec.parameters if not p.required})
        try:
            env = fn(**args)
        except Exception as exc:
            return [f"raised {type(exc).__name__}: {exc}"]

        problems = []
        if not is_envelope(env):
            problems.append(f"keys are {tuple(env) if isinstance(env, dict) else type(env).__name__}")
            return problems
        if env["module"] != spec.module or env["tool"] != spec.name:
            problems.append(f"identity is {env['module']}.{env['tool']}")
        if env["status"] not in VALID_STATUS:
            problems.append(f"invalid status {env['status']!r}")
        if not isinstance(env["data"], dict):
            problems.append("data is not a dict")
        return problems

    def test_declared_tools_return_valid_envelopes(self):
        yaml_text = (
            "module: demo\n"
            "rexcode: DEM\n"
            "description: Harness fixture.\n"
            "tools:\n"
            "  - name: demo_read\n"
            "    rexname: DEMOR000\n"
            "    risk: green\n"
            "    description: Reads a demo item.\n"
            "    parameters:\n"
            "      - name: item\n"
            "        type: string\n"
            "        required: true\n"
            "        description: Item name.\n"
            "  - name: demo_count\n"
            "    rexname: DEMOR000\n"
            "    risk: green\n"
            "    description: Counts demo items.\n"
            "    parameters:\n"
            "      - name: limit\n"
            "        type: integer\n"
            "        required: false\n"
            "        default: 10\n"
            "        description: Maximum count.\n"
        )

        @contract("demo", "demo_read")
        def demo_read(item: str) -> dict:
            return ok(data={"item": item})

        @contract("demo", "demo_count")
        def demo_count(limit: int = 10):
            return not_found(message="none")

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "demo").mkdir()
            (Path(tmp) / "demo" / "demo.yaml").write_text(yaml_text, encoding="utf-8")
            specs = load_module_specs(["demo"], Path(tmp))["demo"]

        implementations = {"demo_read": demo_read, "demo_count": demo_count}
        for spec in specs:
            with self.subTest(tool=spec.name):
                if spec.dev_tool:
                    self.skipTest("dev_tool entries live outside the envelope contract")
                self.assertEqual(self._problems(spec, implementations[spec.name]), [])

    def test_undecorated_tool_is_flagged(self):
        yaml_text = (
            "module: demo\nrexcode: DEM\ndescription: Harness fixture.\ntools:\n"
            "  - name: demo_raw\n    rexname: DEMOR000\n    risk: green\n    description: Raw dict.\n    parameters: []\n"
        )

        def demo_raw() -> dict:
            return {"status": "ok"}

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "demo").mkdir()
            (Path(tmp) / "demo" / "demo.yaml").write_text(yaml_text, encoding="utf-8")
            spec = load_module_specs(["demo"], Path(tmp))["demo"][0]

        self.assertTrue(self._problems(spec, demo_raw))


if __name__ == "__main__":
    unittest.main()
