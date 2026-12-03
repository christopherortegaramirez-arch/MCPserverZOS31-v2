import tempfile
import unittest
from pathlib import Path

from engine.contract import (
    ENVELOPE_KEYS,
    CatalogError,
    _load_catalog,
    build_envelope,
    contract,
    fail,
    not_found,
    ok,
)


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
        self.assertEqual(env["message"], "raw text Check the RACF permissions of the technical user; do not retry blindly.")

    def test_ok_status_never_adds_hints(self):
        env = build_envelope("ds", "ds_read", ok(code="NOT_FOUND"))
        self.assertEqual(env["message"], "")


class DecoratorTests(unittest.TestCase):
    def test_exception_mapping(self):
        cases = [
            (ValueError("bad dsn"), "INVALID_INPUT"),
            (ConnectionError("link down"), "SSH_ERROR"),
            (RuntimeError("boom"), "INTERNAL_ERROR"),
        ]
        for exc, code in cases:
            @contract("ds", "ds_read")
            def tool(exc=exc):
                raise exc

            env = tool()
            self.assertEqual((env["status"], env["code"]), ("error", code))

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


if __name__ == "__main__":
    unittest.main()
