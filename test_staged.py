"""Review an isolated Git index in the presence of unrelated working tree edits."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

import test_git
from review_git import review_commits


@unittest.skipUnless(shutil.which("git"), "Git required")
class StagedTests(unittest.TestCase):
    setUp = test_git.GitReviewTests.setUp
    run_git = test_git.GitReviewTests.run_git
    save = test_git.GitReviewTests.save
    write = test_git.GitReviewTests.write
    cli = test_git.GitReviewTests.cli

    def stage(self, name, text):
        self.write(name, text)
        self.run_git("add", "--", name)

    def test_staged_move_and_unstaged_repair(self):
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.write("index.md", "[Server](guide.md#setup-1)")
        self.write("unsaved.md", "[hidden](absent.md)")
        before = (self.root / ".git" / "index").read_bytes()
        result = self.cli("--staged", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["base_commit"], self.first)
        self.assertIsNone(data["head_commit"])
        self.assertEqual(data["head_kind"], "index")
        self.assertEqual(data["after_files"], 2)
        self.assertEqual(data["introduced"], [])
        self.assertEqual(data["possible_retargets"][0]["suggested_anchor"], "setup-1")
        self.assertEqual((self.root / ".git" / "index").read_bytes(), before)
        self.assertEqual((self.root / "index.md").read_text(), "[Server](guide.md#setup-1)")
        self.assertEqual(self.run_git("rev-parse", "HEAD").decode().strip(), self.first)

    def test_staged_repair_and_unstaged_regression(self):
        self.stage("lost.md", "Found")
        (self.root / "lost.md").unlink()
        self.write("index.md", "[missing](miss.md)")
        result = self.cli("--staged", "--format", "markdown")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("to staged changes", result.stdout)
        self.assertIn("No longer reported: 1", result.stdout)

    def test_staged_delete_with_untracked_replacement(self):
        self.run_git("rm", "--cached", "guide.md")
        result = self.cli("--staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("..index", result.stdout)
        self.assertIn("missing guide.md#setup", result.stdout)

    def test_real_empty_files_and_intent_to_add(self):
        self.stage("empty.md", "")
        self.write("future.md", "Future docs")
        self.run_git("add", "-N", "future.md")
        self.stage("index.md", "[ok](empty.md) [future](future.md)")
        report = review_commits(self.root, "HEAD", staged=True)
        self.assertEqual(report["after_files"], 3)
        self.assertEqual([f["target"] for f in report["introduced"]], ["future.md"])

    def test_symlink_replaces_regular_file(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").decode().strip()
        self.run_git("update-index", "--add", "--cacheinfo", f"120000,{oid},guide.md")
        report = review_commits(self.root, "HEAD", staged=True)
        self.assertEqual(report["after_files"], 1)
        self.assertEqual(report["introduced"][0]["reason"], "missing")

    def test_unmerged_entry_rejected(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").decode().strip()
        unmerged = f"0 {'0' * len(oid)}\tguide.md\n100644 {oid} 2\tguide.md\n"
        subprocess.run(["git", "-C", self.root, "update-index", "--index-info"],
                       input=unmerged, text=True, check=True)
        result = self.cli("--staged", "--format", "json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unmerged", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_nested_directory_and_configured_relative_diff(self):
        folder = self.root / "sub"
        folder.mkdir()
        self.run_git("config", "diff.relative", "true")
        self.stage("outside.md", "[Broken](absent.md)")
        report = review_commits(folder, "HEAD", staged=True)
        self.assertEqual(report["introduced"][0]["source"], "outside.md")

    def test_other_base(self):
        self.write("lost.md", "Fix")
        self.save()
        report = review_commits(self.root, self.first, staged=True)
        self.assertEqual(report["no_longer_reported"], 1)
        self.assertEqual(review_commits(self.root, "HEAD", staged=True)["no_longer_reported"], 0)

    def test_spaces_assets_and_rename(self):
        self.run_git("mv", "guide.md", "renamed file.md")
        self.stage("café.png", "Example")
        self.stage("index.md", "[server](renamed%20file.md#setup) ![icon](caf%C3%A9.png)")
        (self.root / "café.png").unlink()
        data = review_commits(self.root, "HEAD", staged=True)
        self.assertEqual(data["current_problems"], 0)
        self.assertEqual(data["after_files"], 2)

    def test_invalid_combinations(self):
        for args in ((), ("--staged", "--merge-base"), ("--staged", "HEAD", "HEAD")):
            self.assertEqual(self.cli(*args).returncode, 2)

    def test_advisory_policy(self):
        self.stage("index.md", "[Bad](missing.md)")
        result = self.cli("--staged", "--fail-on", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("missing.md", result.stdout)

    def test_bare_repository_rejected(self):
        bare = self.root.parent / "bare.git"
        self.run_git("clone", "--bare", "-q", str(self.root), str(bare))
        with self.assertRaisesRegex(ValueError, "non-bare"):
            review_commits(bare, "HEAD", staged=True)


if __name__ == "__main__":
    unittest.main()
