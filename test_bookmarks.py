"""An outside reader can keep a bookmark after the project fixes all its links."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import test_git
from review_docs import review


class BookmarkTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.before, self.after, self.listing = [Path(tmp.name) / name for name in
                                                 ("before", "after", "saved links.txt")]
        self.listing.write_text("\ufeff\n/guide.md#setup\n", encoding="utf-8")
        self.before.mkdir()
        self.after.mkdir()
        (self.before / "guide.md").write_text("# Setup\nServer\n# Setup\nClient")
        (self.after / "guide.md").write_text("# Setup\nClient\n# Setup\nServer")

    def compare(self, **options):
        return review(self.before, self.after, bookmarks=self.listing, **options)

    def invoke(self, *args):
        return subprocess.run([sys.executable, Path(__file__).with_name("review_docs.py"),
                               self.before, self.after, "--bookmarks", self.listing, *args],
                              text=True, capture_output=True, timeout=15)

    def test_unlinked_bookmark(self):
        plain = review(self.before, self.after)
        self.assertNotIn("bookmark_count", plain)
        self.assertEqual(plain["possible_retargets"], [])
        result = self.compare(explain=True)
        self.assertEqual((result["before_files"], result["after_files"]), (1, 1))
        self.assertEqual(result["bookmark_count"], 1)
        move, = result["possible_retargets"]
        self.assertEqual((move["source"], move["line"]), ("<bookmarks>", 2))
        self.assertEqual(move["suggested_anchor"], "setup-1")
        self.assertEqual(move["evidence"]["matched_line"], 3)
        self.assertNotIn(str(self.listing), json.dumps(result))

    def test_fixed_project_link_does_not_change_external_bookmark(self):
        (self.before / "index.md").write_text("[Server](guide.md#setup)")
        (self.after / "index.md").write_text("[Server](guide.md#setup-1)")
        move, = self.compare()["possible_retargets"]
        self.assertEqual(move["source"], "<bookmarks>")

    def test_multiple_bookmarks_and_encoded_paths(self):
        self.listing.write_text("guide.md#setup-1\n\nmy%20file.MD#caf%C3%A9\n")
        for folder in (self.before, self.after):
            (folder / "my file.MD").write_text("# Café", encoding="utf-8")
        result = self.compare()
        self.assertEqual(result["bookmark_count"], 2)
        self.assertFalse(result["introduced"])
        self.assertEqual(result["possible_retargets"][0]["suggested_anchor"], "setup")

    def test_missing_file_and_heading(self):
        (self.after / "guide.md").write_text("# New")
        self.assertEqual(self.compare()["introduced"][0]["reason"], "missing anchor")
        (self.after / "other.md").touch()
        (self.after / "guide.md").unlink()
        item, = self.compare()["introduced"]
        self.assertEqual(item, dict(source="<bookmarks>", line=2, reason="missing",
                                    target="/guide.md#setup"))
        (self.after / "guide.md").mkdir()
        self.assertEqual(self.compare()["introduced"][0]["reason"], "expected Markdown file")

    def test_reject_unusable_baseline_and_invalid_input(self):
        for row in ("", "\n", "https://example.org/a.md#go", "//example.org/a.md#go",
                    "guide.md#no", "guide.md", "#setup", "guide.md?x=1#setup",
                    ".git/guide.md#setup", "%2e%2e/guide.md#setup", "image.png#setup",
                    "missing.md#setup", "a%5cb.md#setup", "guide.md%00.md#setup"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.listing.write_text(row)
                self.compare()

    def test_unreadable_and_ambiguous_baseline(self):
        for text in (b"\xff", b'# Setup\n<a name="setup"></a>'):
            (self.before / "guide.md").write_bytes(text)
            with self.assertRaisesRegex(ValueError, "Bookmark line 2"):
                self.compare()

    def test_linked_directory_fails_in_baseline(self):
        try:
            (self.before / "alias").symlink_to(self.before, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.listing.write_text("alias/guide.md#setup")
        with self.assertRaisesRegex(ValueError, "symlink path"):
            self.compare()

    def test_cli_and_exit_policies(self):
        result = self.invoke("--format", "markdown", "--fail-on", "new")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Saved bookmarks checked: 1", result.stdout)
        self.assertIn("<bookmarks>:2", result.stdout)
        self.assertEqual(self.invoke().returncode, 1)
        (self.after / "guide.md").write_text("# Gone")
        self.assertEqual(self.invoke("--fail-on", "new").returncode, 1)
        self.listing.write_text("guide.md#gone")
        self.assertEqual(self.invoke("--fail-on", "never").returncode, 2)


@unittest.skipUnless(shutil.which("git"), "Git required")
class GitBookmarkTests(unittest.TestCase):
    setUp = test_git.GitReviewTests.setUp
    run_git = test_git.GitReviewTests.run_git
    save = test_git.GitReviewTests.save
    write = test_git.GitReviewTests.write
    cli = test_git.GitReviewTests.cli

    def test_external_list_for_staged_and_committed_versions(self):
        saved = self.root.parent / "client.txt"
        saved.write_text("guide.md#setup-1")
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.run_git("add", "guide.md")
        options = ["--format", "json", "--bookmarks", str(saved)]
        staged = self.cli("--staged", *options)
        head = self.save()
        committed = self.cli(self.first, head, *options)
        for result in (staged, committed):
            self.assertEqual(result.returncode, 1, result.stderr)
            data = json.loads(result.stdout)
            self.assertEqual(data["bookmark_count"], 1)
            self.assertEqual({m["source"] for m in data["possible_retargets"]},
                             {"<bookmarks>", "index.md"})
