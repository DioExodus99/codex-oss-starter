"""Check links that keep their address while the text below a marker changes."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from review_docs import review
import test_git


ROOT = Path(__file__).resolve().parent
BEFORE = ROOT / "examples" / "markers-before"
AFTER = ROOT / "examples" / "markers-after"


class MarkerReviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.old, self.new = (Path(temp.name) / name for name in ("old", "new"))
        for path in (self.old, self.new):
            path.mkdir()
            (path / "index.md").write_text("[Server](guide.md#server)")
        self.first = '# Setup\n<a id="server"></a>\nServer'
        self.other = '# Setup\n<a id="client"></a>\nClient'
        self.original = self.first + "\n" + self.other
        self.swapped = self.first.replace("Server", "Client") + "\n" + self.other.replace("Client", "Server")
        (self.old / "guide.md").write_text(self.original)

    def inspect(self, text, **options):
        (self.new / "guide.md").write_text(text)
        return review(self.old, self.new, check_markers=True, **options)

    def test_opt_in_and_same_file_link(self):
        self.assertEqual(review(BEFORE, AFTER)["possible_retargets"], [])
        result = review(BEFORE, AFTER, check_markers=True)
        self.assertFalse(result["introduced"])
        item, = result["possible_retargets"]
        self.assertEqual(item["suggested_anchor"], "client")
        self.assertEqual(item["evidence"], dict(match="marker_conflict", before_line=4,
                                                landing_line=4, matched_line=7))

    def test_marker_travels(self):
        result = self.inspect(self.other + "\n" + self.first, follow_edits=True)
        self.assertEqual(result["possible_retargets"], [])

    def test_empty_rewritten_or_repeated_text(self):
        for content in ("Client", "Server", "", "Server\n# Setup\nServer"):
            revised = self.first.replace("Server", "New") + "\n# Setup\n" + content
            flags = self.inspect(revised)["possible_retargets"]
            self.assertEqual(len(flags), int(content == "Server"))
            if flags:
                self.assertEqual(flags[0]["suggested_anchor"], "setup-1")

    def test_original_repeated_body_suppresses_conflict(self):
        (self.old / "guide.md").write_text(self.original + "\n# Setup\nServer")
        self.assertFalse(self.inspect(self.swapped)["possible_retargets"])

    def test_ambiguous_or_removed_marker_is_a_problem_instead(self):
        for text, reason in ((self.swapped.replace('id="server"', 'id="other"'), "missing anchor"),
                             (self.swapped + '\n<a name="server"></a>', "ambiguous anchor")):
            result = self.inspect(text)
            self.assertEqual([item["reason"] for item in result["introduced"]], [reason])
            self.assertFalse(result["possible_retargets"])

    def test_no_safe_candidate(self):
        text = self.first.replace("Server", "Other") + '\n<a id="setup-1"></a>\n# Setup\nServer'
        self.assertFalse(self.inspect(text)["possible_retargets"])

    def test_external_bookmark_and_repaired_source(self):
        saved = self.old.parent / "addresses.txt"
        saved.write_text("guide.md#server")
        (self.new / "index.md").write_text("[Server](guide.md#client)")
        result = self.inspect(self.swapped, bookmarks=saved)
        warning, = result["possible_retargets"]
        self.assertEqual(warning["source"], "<bookmarks>")

    def test_unreferenced_marker(self):
        for root in (self.old, self.new):
            (root / "index.md").write_text("no links")
        self.assertFalse(self.inspect(self.swapped)["possible_retargets"])

    def test_folder_cli_policy_and_message(self):
        for policy, status in (("new", 0), ("all", 1)):
            result = subprocess.run([sys.executable, ROOT / "review_docs.py", BEFORE, AFTER,
                                     "--check-markers", "--fail-on", policy],
                                    text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, status, result.stderr)
            self.assertIn("marker conflict", result.stdout)
            self.assertIn("review #client", result.stdout)


@unittest.skipUnless(shutil.which("git"), "Git required")
class StagedMarkerTests(unittest.TestCase):
    setUp = test_git.GitReviewTests.setUp
    run_git = test_git.GitReviewTests.run_git
    save = test_git.GitReviewTests.save
    write = test_git.GitReviewTests.write
    cli = test_git.GitReviewTests.cli

    def test_index_and_commit_agree(self):
        self.write("index.md", (BEFORE / "index.md").read_text())
        base = self.save()
        self.write("index.md", (AFTER / "index.md").read_text())
        self.run_git("add", "index.md")
        options = ["--check-markers", "--format", "json"]
        self.assertEqual(self.cli("--staged").returncode, 0)
        staged = self.cli("--staged", *options)
        head = self.save()
        committed = self.cli(base, head, *options)
        for result in (staged, committed):
            self.assertEqual(result.returncode, 1, result.stderr)
            item, = json.loads(result.stdout)["possible_retargets"]
            self.assertEqual(item["evidence"]["match"], "marker_conflict")
