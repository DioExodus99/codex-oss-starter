"""End-to-end tests use temporary projects and the active Python interpreter."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.script = Path(__file__).resolve().with_name("check_links.py")

    def invoke(self, *args):
        return subprocess.run([sys.executable, str(self.script), *args], cwd=self.root,
                              capture_output=True, text=True, timeout=10)

    def report(self, status, *args):
        run = self.invoke("--format", "json", *args)
        self.assertEqual(run.returncode, status, run.stderr)
        self.assertEqual(run.stderr, "")
        result = json.loads(run.stdout)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["problems"], len(result["findings"]))
        return result

    def test_compatibility(self):
        (self.root / "doc.md").write_text("[lost](lost.md)")
        run = self.invoke()
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, "Markdown files: 1. Problems: 1.\n")
        self.assertEqual(run.stderr, "doc.md:1: missing: lost.md\n")

    def test_order_and_line_numbers(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "z.MD").write_text("[x](../../elsewhere)")
        (self.root / "a.md").write_text("# Read\n[hello](a%20b)\n")
        a = self.report(1)
        self.assertEqual(a, self.report(1, "."))
        self.assertEqual(a["files"], 2)
        self.assertEqual(a["findings"], [
            dict(source="a.md", line=2, reason="missing", target="a%20b"),
            dict(source="docs/z.MD", line=1, reason="outside root", target="../../elsewhere")])

    def test_empty(self):
        self.assertEqual(self.report(0)["files"], 0)
        self.assertEqual(self.report(1, "--fail-empty")["findings"][0]["reason"],
                         "no Markdown files")

    def test_invalid_directory(self):
        run = self.invoke("--format", "json", "absent")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")

    def test_bad_encoding(self):
        (self.root / "bad.md").write_bytes(b"\xff")
        self.assertEqual(self.report(1)["findings"],
                         [dict(source="bad.md", line=None, reason="invalid UTF-8", target=None)])

    def test_bom(self):
        (self.root / "a.md").write_text("```\n[x](missing)\n```", encoding="utf-8-sig")
        self.assertEqual(self.report(0, "--fail-empty")["files"], 1)

    def test_skipped_directories(self):
        for folder in (".venv", ".git", "__pycache__", "node_modules"):
            skip = self.root / folder
            skip.mkdir()
            (skip / "a.md").write_text("[a](missing)")
        self.assertEqual(self.report(0)["files"], 0)

    def test_hidden_source_link(self):
        (self.root / "real.md").touch()
        try:
            (self.root / "alias.md").symlink_to(self.root / "real.md")
            (self.root / "sub").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.report(0)["files"], 1)


if __name__ == "__main__":
    unittest.main()
