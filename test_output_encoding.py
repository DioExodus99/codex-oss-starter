"""Exercise restricted stdout encodings without changing the interpreter locale."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parent


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.before, self.after = self.root / "old", self.root / "new"
        for path in (self.before, self.after):
            path.mkdir()
            (path / "index.md").write_text("[server](guide.md#東京)", encoding="utf-8")
        (self.before / "guide.md").write_text("# 東京\nServer\n# 東京\nClient", encoding="utf-8")
        (self.after / "guide.md").write_text("# 東京\nClient\n# 東京\nServer", encoding="utf-8")

    def cli(self, command, *args, encoding="ascii"):
        env = dict(os.environ, PYTHONIOENCODING=encoding + ":strict")
        result = subprocess.run([sys.executable, ROOT / command, *args], cwd=self.root, env=env,
                                capture_output=True, text=True, encoding=encoding, timeout=15)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_builder_reports_checksum_without_changing_path(self):
        reference = None
        for encoding in ("cp1252", "ascii", "utf-8"):
            name = f"東京 {encoding}.pyz"
            with self.subTest(encoding=encoding):
                result = self.cli("build_tool.py", name, encoding=encoding)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = (self.root / name).read_bytes()
                if reference is None:
                    reference = data
                self.assertEqual(data, reference)
                expected = name if encoding == "utf-8" else r"\u6771\u4eac " + encoding + ".pyz"
                self.assertEqual(result.stdout, f"{sha256(data).hexdigest()}  {expected}\n")
                self.assertEqual(self.cli("build_tool.py", name, encoding=encoding).returncode, 2)
                self.assertEqual((self.root / name).read_bytes(), data)

    @unittest.skipIf(os.name == "nt", "POSIX filenames")
    def test_builder_keeps_a_single_output_line(self):
        name = "first\nsecond.pyz"
        result = self.cli("build_tool.py", name)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / name).is_file())
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertIn(r"first\nsecond.pyz", result.stdout)

    def test_ascii_markdown_no_regression(self):
        result = self.cli("review_docs.py", ROOT / "examples/before", ROOT / "examples/after",
                          "--format", "markdown", "--fail-on", "new")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Possible section moves (1)", result.stdout)

    def test_text_and_markdown_preserve_policy(self):
        for mode in ("text", "markdown"):
            for encoding in ("cp1252", "ascii", "utf-8"):
                with self.subTest(mode=mode, encoding=encoding):
                    result = self.cli("review_docs.py", self.before, self.after, "--format", mode,
                                      encoding=encoding)
                    self.assertEqual(result.returncode, 1)
                    expected = "東京-1" if encoding == "utf-8" else r"\u6771\u4eac-1"
                    self.assertIn(expected, result.stdout)

    def test_json_round_trip(self):
        result = self.cli("review_docs.py", self.before, self.after, "--format", "json")
        self.assertEqual(result.returncode, 1)
        item, = json.loads(result.stdout)["possible_retargets"]
        self.assertEqual(item["suggested_anchor"], "東京-1")
        self.assertEqual(item["target"], "guide.md#東京")

    def test_compare_sections(self):
        result = self.cli("compare_sections.py", self.before / "guide.md", self.after / "guide.md")
        self.assertEqual(result.returncode, 1)
        self.assertIn(r"\u6771\u4eac-1", result.stdout)

    @unittest.skipUnless(shutil.which("git"), "Git required")
    def test_history_and_git_review(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                            "-c", "commit.gpgsign=false", *args], check=True, cwd=self.root,
                           capture_output=True)
        git("init", "-q")
        for path in (self.before, self.after):
            shutil.copyfile(path / "guide.md", self.root / "guide.md")
            git("add", "guide.md")
            git("commit", "-qm", "Snapshot")
        for option in ([], ["--summary"], ["--format", "markdown"]):
            result = self.cli("trace_section.py", "guide.md", "東京", "HEAD~1", *option)
            self.assertEqual(result.returncode, 1)
            self.assertIn(r"\u6771\u4eac", result.stdout)
        git("add", "new/index.md", "new/guide.md")
        result = self.cli("review_git.py", "--staged", "--format", "markdown")
        self.assertEqual(result.returncode, 0)
