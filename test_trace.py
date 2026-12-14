"""Synthetic Git histories with independently known bookmark changes."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_git
from trace_section import trace


@unittest.skipUnless(shutil.which("git"), "Git required")
class TraceTests(unittest.TestCase):
    setUp = test_git.GitReviewTests.setUp
    run_git = test_git.GitReviewTests.run_git
    save = test_git.GitReviewTests.save
    write = test_git.GitReviewTests.write

    def cli(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("trace_section.py")),
                               "--repo", self.root, *args], text=True, capture_output=True)

    def change(self, text):
        self.write("guide.md", text)
        return self.save()

    def test_hidden_intermediate_move(self):
        self.write("unrelated.md", "Unrelated change")
        self.save()
        moved = self.change("# Setup\nClient\n# Setup\nServer")
        fixed = self.change("# Setup\nServer\n# Setup\nClient")
        self.write("guide.md", "# Uncommitted")
        self.run_git("add", "guide.md")
        self.write("guide.md", "# Another edit")
        status = self.run_git("status", "--porcelain")
        result = self.cli("guide.md", "#setup", self.first, "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["commits_checked"], 4)
        self.assertEqual(data["first_change"], moved)
        self.assertEqual(data["head_commit"], fixed)
        self.assertEqual([e["status"] for e in data["events"]], ["same", "moved", "same"])
        self.assertEqual(data["events"][1]["matched_anchor"], "setup-1")
        self.assertEqual(data["events"][1]["matched_line"], 3)
        self.assertEqual(data["events"][1]["landing_line"], 1)
        self.assertNotIn("Server", result.stdout)
        self.assertEqual(self.run_git("status", "--porcelain"), status)
        self.assertEqual(self.run_git("show", ":guide.md"), b"# Uncommitted")
        self.assertEqual((self.root / "guide.md").read_text(), "# Another edit")

    def test_text_report(self):
        changed = self.change("# Setup\nOther\n# Setup\nServer")
        report = self.cli("guide.md", "setup", self.first)
        self.assertIn(f"First revision to review: {changed}", report.stdout)
        self.assertIn("match #setup-1 line 3", report.stdout)

    def test_rewrite_and_reappearance(self):
        self.change("# Setup\nNew text")
        self.change("# Setup\nServer")
        data = trace(self.root, "guide.md", "setup", self.first)
        self.assertEqual([e["status"] for e in data["events"]], ["same", "unverified", "same"])

    def test_unique_marker_survives_rename(self):
        base = self.change('# Setup\n<a id="server"></a>\nOld')
        self.change('# Install\n<a name="server"></a>\nNew')
        data = trace(self.root, "guide.md", "setup", base)
        self.assertEqual(data["match"], "explicit_anchor")
        self.assertEqual(data["events"][1]["status"], "unresolved")
        self.assertIsNone(data["events"][1]["landing_line"])
        self.assertEqual(data["events"][1]["matched_anchor"], "install")

    def test_lost_file_and_recovery(self):
        (self.root / "guide.md").unlink()
        missing = self.save()
        self.write("other.md", "hello")
        self.save()
        self.change("# Setup\nServer")
        data = trace(self.root, "guide.md", "setup", self.first)
        self.assertEqual(data["first_change"], missing)
        self.assertEqual([e["status"] for e in data["events"]], ["same", "unavailable", "same"])

    def test_no_match_when_ambiguous(self):
        self.change("# Setup\nServer\n# Setup\nServer")
        event = trace(self.root, "guide.md", "setup", self.first)["events"][-1]
        self.assertEqual(event["status"], "unverified")
        self.assertNotIn("matched_anchor", event)

    def test_disallow_ambiguous_base(self):
        base = self.change("# Setup\nServer\n# Setup\nServer")
        self.assertEqual(self.cli("guide.md", "setup", base).returncode, 2)
        self.assertEqual(self.cli("guide.md", "no-such-heading", base).returncode, 2)

    def test_limit_does_not_truncate(self):
        self.change("# Setup\nServer")
        self.assertEqual(self.cli("guide.md", "setup", self.first, "--limit", "1").returncode, 2)
        self.assertEqual(self.cli("guide.md", "setup", self.first, "--limit", "2").returncode, 0)

    def test_invalid_paths_and_limits(self):
        for name in ("/tmp/guide.md", "../guide.md", "a/../guide.md", "a.txt", "a\\guide.md"):
            with self.assertRaises(ValueError):
                trace(self.root, name, "setup", self.first)
        for limit in (0, -1, 1001):
            with self.assertRaises(ValueError):
                trace(self.root, "guide.md", "setup", self.first, limit=limit)

    def test_symlink_not_read(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").decode().strip()
        self.run_git("update-index", "--add", "--cacheinfo", f"120000,{oid},guide.md")
        self.run_git("commit", "-qm", "Record symlink")
        data = trace(self.root, "guide.md", "setup", self.first)
        self.assertEqual(data["events"][1]["status"], "unavailable")

    def test_literal_path_and_encoded_anchor(self):
        self.write("guide [1].md", "# Café\nRead")
        base = self.save()
        data = trace(self.root, "guide [1].md", "#caf%C3%A9", base)
        self.assertIsNone(data["first_change"])
        self.assertEqual(data["anchor"], "café")

    def test_disjoint_branch(self):
        base = self.change("# Setup\nUnrelated")
        self.run_git("checkout", "-q", "--detach", self.first)
        self.change("# Setup\nServer")
        with self.assertRaisesRegex(ValueError, "first-parent"):
            trace(self.root, "guide.md", "setup", base)

    def test_merge_reports_integration_commit(self):
        self.run_git("checkout", "-qb", "other-docs")
        side = self.change("# Setup\nClient\n# Setup\nServer")
        self.run_git("checkout", "-q", "--detach", self.first)
        self.write("main.md", "Unrelated mainline work")
        self.save()
        self.run_git("merge", "-q", "--no-ff", "-m", "Integrate edited guide", side)
        merge = self.run_git("rev-parse", "HEAD").decode().strip()
        data = trace(self.root, "guide.md", "setup", self.first)
        self.assertEqual(data["commits_checked"], 3)
        self.assertEqual(data["first_change"], merge)
        self.assertEqual([e["commit"] for e in data["events"]], [self.first, merge])
        with self.assertRaisesRegex(ValueError, "first-parent"):
            trace(self.root, "guide.md", "setup", side)

    def test_path_is_relative_to_repository_root(self):
        (self.root / "nested").mkdir()
        self.write("nested/guide.md", "# Setup\nOther instructions")
        self.save()
        data = trace(self.root / "nested", "guide.md", "setup", self.first)
        self.assertIsNone(data["first_change"])
        self.assertEqual(len(data["events"]), 1)

    def test_non_utf8_data_fails_without_partial_report(self):
        (self.root / "guide.md").write_bytes(b"# Setup\n\xff")
        self.save()
        result = self.cli("guide.md", "setup", self.first, "--format", "json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")

    def test_fixed_head_excludes_later_commits(self):
        self.change("# Setup\nEdited")
        result = self.cli("guide.md", "setup", self.first, self.first, "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["commits_checked"], 1)


if __name__ == "__main__":
    unittest.main()
