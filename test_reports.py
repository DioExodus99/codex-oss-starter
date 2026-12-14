import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from review_docs import markdown_report


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.before = Path(tmp.name) / "before"
        self.after = Path(tmp.name) / "after"
        for folder in (self.before, self.after):
            folder.mkdir()
            (folder / "index.md").write_text("[old](old.md)")

    def cli(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("review_docs.py")),
                               self.before, self.after, *args], text=True, capture_output=True)

    def test_clean_summary(self):
        result = self.cli("--format", "markdown")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("New problems (0)", result.stdout)
        self.assertIn("Possible section moves (0)", result.stdout)

    def test_failure_policy_preserves_json(self):
        (self.after / "index.md").write_text("[new](new.md)")
        strict = self.cli("--format", "json", "--fail-on", "new")
        advisory = self.cli("--format", "json", "--fail-on", "never")
        self.assertEqual(strict.returncode, 1)
        self.assertEqual(advisory.returncode, 0)
        self.assertEqual(strict.stdout, advisory.stdout)
        self.assertEqual(json.loads(advisory.stdout)["introduced"][0]["target"], "new.md")

    def test_advisory_still_reports_input_errors(self):
        (self.after / "index.md").unlink()
        self.assertEqual(self.cli("--fail-on", "never").returncode, 2)

    def test_summary_limits_and_cleared_count(self):
        (self.after / "index.md").write_text("".join(f"[x](file{i}.md)\n" for i in range(52)))
        result = self.cli("--format", "markdown", "--fail-on", "new")
        self.assertEqual(result.returncode, 1)
        self.assertIn("No longer reported: 1", result.stdout)
        self.assertIn("New problems (52)", result.stdout)
        self.assertEqual(result.stdout.count("- index.md:"), 50)
        self.assertIn("2 more in this group", result.stdout)

    def test_unusual_names_stay_inside_fence(self):
        item = dict(source="x\n```\r\n## Fake\u202e", line=None, reason="missing", target="x"*800)
        report = markdown_report(dict(before_files=1, after_files=1, no_longer_reported=0,
                                      introduced=[item], possible_retargets=[]))
        self.assertEqual(report.count("```"), 2)
        self.assertNotIn("\n## Fake", report)
        self.assertNotIn("\u202e", report)
        self.assertIn(r"x\n\x60\x60\x60", report)
        self.assertLessEqual(max(map(len, report.splitlines())), 502)
