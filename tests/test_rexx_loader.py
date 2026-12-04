import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine.rexx import loader
from engine.rexx.loader import DIAG_KEYWORD, MSG_KEYWORD, TemplateError, render_template
from engine.rexx.output import RexxOutputError, parse_output

REAL_TEMPLATES = Path(loader.TEMPLATES_DIR)
BODY = 'address TSO\n"LISTUSER {{USERID}}"\ncall finish\n'


def _ebcdic(text: str) -> str:
    return text.encode("cp037").hex()


class OutputParserTests(unittest.TestCase):
    def test_decodes_rows_and_messages_by_level(self):
        stdout = "\n".join([
            f"MCP_TEST|noise|ignored",
            f"MCP_ROW|{_ebcdic('KH0200')}|{_ebcdic('JOB00038')}|||{_ebcdic('CC 0000')}|",
            f"{MSG_KEYWORD}|JESLJW05|{_ebcdic('Partial spool')}",
            f"{MSG_KEYWORD}|JESLJI01|{_ebcdic('TODO OK')}",
        ])
        result = parse_output(stdout)
        self.assertEqual(result.rows, [("KH0200", "JOB00038", "", "", "CC 0000", "")])
        self.assertEqual([m.level for m in result.messages], ["warning", "info"])
        self.assertEqual(result.messages[0].code, "JESLJW05")
        self.assertEqual(result.messages[0].text, "Partial spool")

    def test_unknown_level_fails(self):
        with self.assertRaisesRegex(RexxOutputError, "unknown message level"):
            parse_output(f"{MSG_KEYWORD}|JESLJX01|{_ebcdic('x')}")

    def test_malformed_count_raises_with_offending_line(self):
        with self.assertRaisesRegex(RexxOutputError, r"MCP_CNT\|abc"):
            parse_output("MCP_CNT|abc")


class RenderTemplateTests(unittest.TestCase):

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.dir = Path(self._dir.name)
        for name in ("_header.rexx", "_footer.rexx"):
            (self.dir / name).write_text((REAL_TEMPLATES / name).read_text(encoding="utf-8"),
                                         encoding="utf-8")
        (self.dir / "RACDU000.rexx").write_text(BODY, encoding="utf-8")
        patcher = mock.patch.object(loader, "TEMPLATES_DIR", self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._dir.cleanup)

    def test_renders_header_body_footer_in_order(self):
        script = render_template("RACDU000", USERID="SMITH")
        self.assertTrue(script.startswith("/* REXX"))
        self.assertIn('rexname = "RACDU000"', script)
        self.assertLess(script.index('"LISTUSER SMITH"'), script.index("finish:"))
        self.assertIn(f'say "{MSG_KEYWORD}|"', script)
        self.assertNotIn("{{", script)

    def test_missing_value_raises(self):
        with self.assertRaisesRegex(TemplateError, "USERID"):
            render_template("RACDU000")

    def test_unused_constant_raises(self):
        (self.dir / "RACDU000.rexx").write_text("call finish\n", encoding="utf-8")
        with self.assertRaisesRegex(TemplateError, "not used"):
            render_template("RACDU000", USERID="SMITH")

    def test_userid_injection_is_rejected(self):
        for bad in ("SMITH'; x", "1ABC", "TOOLONGUSER"):
            with self.subTest(value=bad), self.assertRaises(TemplateError):
                render_template("RACDU000", USERID=bad)

    def test_invalid_rexname_is_rejected(self):
        with self.assertRaises(TemplateError):
            render_template("racdu000", USERID="SMITH")

    def test_malformed_placeholder_left_in_body_raises(self):
        (self.dir / "RACDU000.rexx").write_text('say "{{lower}}"\ncall finish\n', encoding="utf-8")
        with self.assertRaises(TemplateError):
            render_template("RACDU000")


class RealTemplateTests(unittest.TestCase):
    def test_header_and_footer_lines_fit_72_columns(self):
        for name in ("_header.rexx", "_footer.rexx"):
            for number, line in enumerate((REAL_TEMPLATES / name).read_text(encoding="utf-8").splitlines(), 1):
                with self.subTest(file=name, line=number):
                    self.assertLessEqual(len(line), 72)


if __name__ == "__main__":
    unittest.main()
