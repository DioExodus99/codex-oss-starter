import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from review_git import relative_path, review_commits


@unittest.skipUnless(shutil.which("git"), "Git required")
class GitReviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "with spaces"
        self.root.mkdir()
        self.run_git("init", "-q")
        self.write("index.md", "[Server](guide.md#setup)\n[Old](lost.md)")
        self.write("guide.md", "# Setup\nServer\n# Setup\nClient")
        self.first = self.save()

    def run_git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), "-c", "user.name=Example",
                                        "-c", "user.email=test@example.invalid",
                                        "-c", "commit.gpgsign=false", *args])

    def write(self, path, content):
        (self.root / path).write_text(content, encoding="utf-8")

    def save(self):
        self.run_git("add", "-A")
        self.run_git("commit", "-qm", "Test snapshot")
        return self.run_git("rev-parse", "HEAD").decode().strip()

    def cli(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("review_git.py")),
                               "--repo", str(self.root), *args], text=True, capture_output=True)

    def test_follow_edits_in_git(self):
        block = "# Setup\nStart the server.\nCheck the local logs."
        self.write("guide.md", block + "\n# Setup\nClient")
        previous = self.save()
        self.write("guide.md", "# Setup\nClient\n" + block + "\nMore information.")
        head = self.save()
        self.assertEqual(self.cli(previous, head).returncode, 0)
        result = self.cli(previous, head, "--follow-edits", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        warning, = json.loads(result.stdout)["possible_retargets"]
        self.assertEqual(warning["evidence"]["matched_lines"], 2)
        self.assertEqual(warning["suggested_anchor"], "setup-1")

    def test_explain_git_json_and_summary(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        head = self.save()
        args = (self.first, head, "--fail-on", "new", "--explain", "--format")
        result = self.cli(*args, "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        warning, = json.loads(result.stdout)["possible_retargets"]
        self.assertEqual(warning["evidence"], dict(match="exact_body", before_line=1,
                                                   landing_line=1, matched_line=3))
        self.assertIn("same section body on line 3", self.cli(*args, "markdown").stdout)

    def test_summary_keeps_moves_advisory(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        head = self.save()
        args = (self.first, head, "--format", "markdown")
        strict = self.cli(*args)
        advisory = self.cli(*args, "--fail-on", "new")
        self.assertEqual(strict.returncode, 1)
        self.assertEqual(advisory.returncode, 0, advisory.stderr)
        self.assertEqual(strict.stdout, advisory.stdout)
        self.assertIn(f"{self.first[:12]} to {head[:12]}", advisory.stdout)
        self.assertIn("Possible section moves (1)", advisory.stdout)
        self.assertIn("index.md:1: check guide.md#setup (review #setup-1)", advisory.stdout)

    def test_move_and_uncommitted_edits(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        second = self.save()
        self.write("index.md", "staged")
        self.run_git("add", "index.md")
        self.write("index.md", "unstaged")
        self.write("untracked.md", "[ignored](missing.md)")
        state = self.run_git("status", "--porcelain")
        result = self.cli("HEAD~1", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual((data["base_commit"], data["head_commit"]), (self.first, second))
        self.assertEqual(data["introduced"], [])
        self.assertEqual(data["possible_retargets"][0]["suggested_anchor"], "setup-1")
        self.assertEqual(state, self.run_git("status", "--porcelain"))
        self.assertEqual(self.run_git("show", ":index.md"), b"staged")
        self.assertEqual((self.root / "index.md").read_text(), "unstaged")

    def test_batch_reader_requires_complete_matching_objects(self):
        from unittest.mock import patch
        from review_git import read_blobs
        oid = b"a" * 40
        valid = oid + b" blob 3\na\nb\n"
        for reply in (b"", oid + b" missing\n", valid[:-1], valid + b"unexpected",
                      valid.replace(b"blob", b"tree"), valid.replace(b"3", b"-1"),
                      valid.replace(oid, b"b"*40)):
            with self.subTest(reply=reply), patch("review_git.git", return_value=reply):
                with self.assertRaises(ValueError):
                    list(read_blobs(self.root, [oid]))
        with patch("review_git.git", return_value=valid):
            self.assertEqual(list(read_blobs(self.root, [oid])), [b"a\nb"])

    def test_assets_and_multiple_batches(self):
        (self.root / "my asset.png").write_bytes(b"\xff\0")
        for i in range(35):
            self.write(f"café {i}.md", "[asset](my%20asset.png)")
        second = self.save()
        self.assertEqual(self.cli(self.first).returncode, 0)
        (self.root / "my asset.png").unlink()
        self.save()
        report = review_commits(self.root, second)
        self.assertEqual(len(report["introduced"]), 35)
        self.assertEqual(report["previous_problems"], 1)

    def test_diverged_branches(self):
        self.write("lost.md", "fixed on base only")
        base = self.save()
        self.run_git("checkout", "-q", "--detach", self.first)
        self.write("note.md", "new on topic")
        head = self.save()
        self.assertEqual(self.cli(base, head).returncode, 1)
        report = review_commits(self.root, base, head, merge_base=True)
        self.assertEqual(report["base_commit"], self.first)
        self.assertEqual(report["introduced"], [])

    def test_bad_revision(self):
        self.assertEqual(self.cli("no-such-ref").returncode, 2)
        with self.assertRaises(ValueError):
            review_commits(self.root, "--help")

    def test_git_symlink_is_not_followed(self):
        oid = subprocess.check_output(["git", "-C", str(self.root), "hash-object", "-w", "--stdin"],
                                      input=b"guide.md").decode().strip()
        self.run_git("update-index", "--add", "--cacheinfo", f"120000,{oid},alias.md")
        self.run_git("commit", "-qm", "symlink")
        self.assertEqual(review_commits(self.root, self.first)["after_files"], 2)

    def test_unsafe_names(self):
        for name in ("../guide", "/outside", "a/./b", "C:/escape", "a\\b"):
            with self.assertRaises(ValueError):
                relative_path(name)
