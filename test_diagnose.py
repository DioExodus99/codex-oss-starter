"""Exercise the guided CLI without network access or a terminal."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from build_tool import bundle


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.page = self.root / "index.md"

    def run_guide(self, answers, *args, archive=False):
        program = Path(__file__).resolve().parent
        if archive:
            program = self.root / "docs.pyz"
            program.write_bytes(bundle())
        return subprocess.run([sys.executable, "-I", program, "diagnose", *args],
                              cwd=self.root, text=True, input=answers, capture_output=True, timeout=10)

    def test_demo_in_source_and_bundle(self):
        for archive in (False, True):
            result = self.run_guide("0\n1\n1\n", "--demo", archive=archive)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Choose a listed number", result.stdout)
            self.assertIn("#quick-install", result.stdout)
        self.assertFalse(self.page.exists())

    def test_branch_and_no_edits(self):
        text = "[a](#start) [b](lost.md)\n\n## Starting"
        self.page.write_text(text)
        for answers, expected in [("1\n1\n", "#starting"), ("1\n2\n", "new page"),
                                  ("1\n3\n", "last working"), ("2\n2\n", "Restore")]:
            result = self.run_guide(answers)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(expected, result.stdout)
        self.assertEqual(self.page.read_text(), text)

    def test_clean_empty_and_quit(self):
        self.assertEqual(self.run_guide("").returncode, 1)
        self.page.write_text("# Home")
        self.assertEqual(self.run_guide("").returncode, 0)
        self.page.write_text("[a](#gone)")
        for answer in ("", "q\n", "1\n"):
            result = self.run_guide(answer)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stderr, "")
        self.assertEqual(self.run_guide("", ".", "--demo").returncode, 2)

    def test_ambiguous_ids_are_not_suggestions(self):
        self.page.write_text('[a](#star)\n\n## Start\n\n<a id="start"></a>')
        self.assertIn("No similar unique", self.run_guide("1\n1\n").stdout)
