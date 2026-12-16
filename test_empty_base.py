"""Check the full index of new and existing repositories without creating a commit."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

import test_git
from review_git import review_commits


@unittest.skipUnless(shutil.which("git"), "Git required")
class EmptyBaseTests(unittest.TestCase):
    run_git = test_git.GitReviewTests.run_git
    write = test_git.GitReviewTests.write
    cli = test_git.GitReviewTests.cli
    save = test_git.GitReviewTests.save

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "first project"
        self.root.mkdir()
        self.run_git("init", "-q", "--template=")
        self.write("README.md", "[Setup](guide.md#setup)")
        self.run_git("add", "README.md")

    def test_first_commit_reports_only_index_and_leaves_objects_untouched(self):
        self.write("guide.md", "## Setup")
        self.write("README.md", "No links in editor")
        git = self.root / ".git"
        index = (git / "index").read_bytes()
        objects = set((git / "objects").rglob("*"))
        result = self.cli("--staged", "--empty-base", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual((data["before_files"], data["after_files"]), (0, 1))
        self.assertEqual((data["base_kind"], data["head_kind"]), ("empty", "index"))
        self.assertIsNone(data["base_commit"])
        self.assertIsNone(data["head_commit"])
        self.assertEqual([f["target"] for f in data["introduced"]], ["guide.md#setup"])
        self.assertEqual(data["possible_retargets"], [])
        self.assertEqual((git / "index").read_bytes(), index)
        self.assertEqual(set((git / "objects").rglob("*")), objects)
        self.assertEqual(self.run_git("rev-list", "--all"), b"")
        self.run_git("add", "guide.md")
        fixed = self.cli("--staged", "--empty-base", "--format", "markdown")
        self.assertEqual(fixed.returncode, 0, fixed.stderr)
        self.assertIn("Comparing empty tree to staged changes", fixed.stdout)

    def test_intent_to_add_and_unstaged_changes(self):
        self.write("guide.md", "## Setup")
        self.run_git("add", "-N", "guide.md")
        result = self.cli("--staged", "--empty-base", "--fail-on", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Reviewing empty..index", result.stdout)
        self.assertIn("missing guide.md#setup", result.stdout)
        self.run_git("add", "guide.md")
        self.write("guide.md", "# Different")
        self.assertEqual(review_commits(self.root, None, staged=True)["current_problems"], 0)

    def test_html_from_empty_base_reports_staged_problems(self):
        path = self.root.parent / "first.html"
        result = self.cli("--staged", "--empty-base", "--html", path)
        self.assertEqual(result.returncode, 1, result.stderr)
        page = path.read_text(encoding="utf-8")
        self.assertIn("Empty tree → Staged changes", page)
        self.assertIn("guide.md#setup", page)

    def test_existing_commit_distinguishes_all_from_new(self):
        self.save()
        self.assertEqual(self.cli("--staged").returncode, 0)
        result = self.cli("--staged", "--empty-base")
        self.assertEqual(result.returncode, 1)
        self.assertIn("New problems: 1", result.stdout)

    def test_never_fall_back_from_an_invalid_base(self):
        for args in (("--staged",), ("--staged", "badref"), ("--empty-base",),
                     ("--staged", "--empty-base", "badref"),
                     ("--staged", "--empty-base", "--merge-base"),
                     ("--staged", "--empty-base", "--bookmarks", "unused")):
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args, "--fail-on", "never").returncode, 2)

    def test_no_head_points_to_explicit_mode(self):
        result = self.cli("--staged")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--staged --empty-base", result.stderr)

    def test_empty_index_still_fails(self):
        self.run_git("rm", "--cached", "-q", "README.md")
        self.assertEqual(self.cli("--staged", "--empty-base", "--fail-on", "never").returncode, 2)
