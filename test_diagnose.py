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

    def test_padded_html_typo_uses_the_fragment_for_matching(self):
        self.page.write_text('<a href="#instal     ">Read</a>\n\n# Install')
        result = self.run_guide("1\n1\n", archive=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("#install", result.stdout)

    def test_ambiguous_ids_are_not_suggestions(self):
        self.page.write_text('[a](#star)\n\n## Start\n\n<a id="start"></a>')
        self.assertIn("No similar unique", self.run_guide("1\n1\n").stdout)

    def test_directory_mismatch_explains_the_repair(self):
        self.page.write_text("[start](index.md/#start)\n\n# Start")
        result = self.run_guide("1\n", archive=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("not a directory", result.stdout)
        self.assertIn("trailing slash", result.stdout)

    def test_guide_rejects_version_number_and_action_changes(self):
        from check_links import scan
        from diagnose import alternatives
        for fragment, heading in [
            ("api-v%32", "API v1"), ("setup-2", "Setup 1"), ("setup-1", "Setup"),
            ("disable-cache", "Enable cache"), ("install", "Uninstall"),
            ("server-api-start", "Server API stop"), ("server", "Observer"),
            ("python-310", "Python 311"), ("start-server", "Restart server"),
        ]:
            with self.subTest(fragment=fragment):
                self.page.write_text(f"[help](#{fragment})\n\n## {heading}")
                item, = scan(self.root, anchors=True)[1]
                self.assertEqual(alternatives(self.root, item), [])

    def test_same_version_typo_points_to_heading_line_in_archive(self):
        self.page.write_text("[help](api.md#api-v2-instal)")
        (self.root / "api.md").write_text(
            "## API v1 instal\n## API v3 instal\n## API v4 instal\n## API v2 install")
        result = self.run_guide("1\n1\n", archive=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("#api-v2-install (line 4)", result.stdout)
        for version in (1, 3, 4):
            self.assertNotIn(f"#api-v{version}", result.stdout)

    def test_custom_id_has_no_invented_heading_line(self):
        self.page.write_text('[a](#instal)\n\n<a id="install"></a>')
        result = self.run_guide("1\n1\n")
        self.assertIn("  #install\n", result.stdout)

    def test_length_limits_only_affect_hints(self):
        for fragment in ("id", "x" * 129):
            with self.subTest(length=len(fragment)):
                self.page.write_text(f"[read](#{fragment})\n\n## {fragment}s")
                result = self.run_guide("1\n1\n")
                self.assertEqual(result.returncode, 1)
                self.assertIn("missing anchor", result.stdout)
                self.assertIn("No similar unique", result.stdout)
