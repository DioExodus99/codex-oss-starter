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

    def test_blob_lines_match_scanner_with_mixed_line_endings(self):
        prefix = "First\u2028part\r\n"
        base = self.change(prefix + "# Setup\rServer\r# Setup\rClient")
        self.change(prefix + "# Setup\nClient\n# Setup\nServer")
        event = trace(self.root, "guide.md", "setup", base)["events"][-1]
        self.assertEqual((event["status"], event["landing_line"], event["matched_line"]),
                         ("moved", 2, 4))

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

    def test_dash_path_after_end_of_options(self):
        (self.root / "-start/demo").mkdir(parents=True)
        path = "-start/demo/README.md"
        self.write(path, "# Setup\nStart the service.")
        base = self.save()
        (self.root / "moved").mkdir()
        (self.root / "-start").rename(self.root / "moved/-start")
        self.save()
        result = self.cli("--find-renames", "--format", "json", "--", path, "setup", base, "HEAD")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["events"][-1]["suggested_document"], "moved/" + path)

    def test_literal_path_and_encoded_anchor(self):
        self.write("guide [1].md", "# Café\nRead")
        base = self.save()
        data = trace(self.root, "guide [1].md", "#caf%C3%A9", base)
        self.assertIsNone(data["first_change"])
        self.assertEqual(data["anchor"], "café")

    def test_ambiguous_base_cannot_hide_a_section_move(self):
        self.run_git("branch", "release", self.first)
        self.change("# Setup\nClient\n# Setup\nServer")
        self.run_git("tag", "release", "HEAD")
        result = self.cli("guide.md", "setup", "release", "--format", "json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("Ambiguous revision", result.stderr)
        report = trace(self.root, "guide.md", "setup", "refs/heads/release")
        self.assertEqual(report["events"][-1]["status"], "moved")

    def test_disjoint_branch(self):
        base = self.change("# Setup\nUnrelated")
        self.run_git("checkout", "-q", "--detach", self.first)
        self.change("# Setup\nServer")
        with self.assertRaisesRegex(ValueError, "first-parent"):
            trace(self.root, "guide.md", "setup", base)

    def test_untracked_build_named_after_head_cannot_block_history(self):
        moved = self.change("# Setup\nClient\n# Setup\nServer")
        build = self.root / moved
        build.mkdir()
        (build / "guide.md").write_text("# Setup\nServer")
        result = self.cli("guide.md", "setup", self.first, "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["first_change"], moved)
        self.assertEqual([e["status"] for e in report["events"]], ["same", "moved"])
        self.assertEqual((build / "guide.md").read_text(), "# Setup\nServer")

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

    def test_repeated_blobs_are_read_and_indexed_once(self):
        import trace_section
        from unittest.mock import patch
        from research.history_replay import fixture
        repo = self.root.parent / "bounded.git"
        ids = fixture(repo, 100)
        calls = []
        run = subprocess.run

        def capture(args, **kwargs):
            calls.append(args[4])
            return run(args, **kwargs)

        with patch.object(subprocess, "run", capture), patch.object(
                trace_section, "index", wraps=trace_section.index) as index:
            report = trace(repo, "guide.md", "setup", ids[0], ids[-1], limit=100)
        self.assertEqual(len(report["events"]), 51)
        self.assertEqual(len(calls), 6)
        self.assertEqual(calls.count("diff-tree"), 1)
        self.assertEqual(calls.count("cat-file"), 1)
        self.assertEqual(index.call_count, 3)
        self.assertIsNot(report["events"][0], report["events"][-1])

    def test_multiple_batches_and_unrelated_change(self):
        revisions = [self.first]
        for n in range(33):
            revisions.append(self.change(f"# Setup\nServer {n}"))
        self.write("other.md", "No change to the guide")
        self.save()
        revisions.append(self.change("# Setup\nServer\n# Setup\nClient"))
        data = trace(self.root, "guide.md", "setup", self.first)
        self.assertEqual([item["commit"] for item in data["events"]], revisions)
        self.assertEqual([item["status"] for item in data["events"]],
                         ["same"] + ["unverified"] * 33 + ["same"])

    def test_file_replaced_by_directory_and_restored(self):
        guide = self.root / "guide.md"
        guide.unlink()
        guide.mkdir()
        self.write("guide.md/guide.md", "# Setup\nClient")
        deleted = self.save()
        self.write("guide.md/second.md", "# Setup\nServer")
        self.save()
        shutil.rmtree(guide)
        restored = self.change("# Setup\nClient\n# Setup\nServer")
        data = trace(self.root, "guide.md", "setup", self.first)
        self.assertEqual([(e["commit"], e["status"]) for e in data["events"]],
                         [(self.first, "same"), (deleted, "unavailable"), (restored, "moved")])

    def test_pathspec_environment_does_not_change_literal_meaning(self):
        import os
        from unittest.mock import patch
        self.write("manual [A].md", "# Setup\nServer")
        self.write("manual A.md", "# Setup\nOther")
        base = self.save()
        self.write("manual [A].md", "# Setup\nClient\n# Setup\nServer")
        head = self.save()
        for name in ("GIT_LITERAL_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_GLOB_PATHSPECS",
                     "GIT_ICASE_PATHSPECS"):
            with self.subTest(name=name), patch.dict(os.environ, {name: "1"}):
                data = trace(self.root, "manual [A].md", "setup", base)
                self.assertEqual(data["first_change"], head)

    @unittest.skipIf(sys.platform == "win32", "POSIX filename")
    def test_filename_with_tab_newline_and_pathspec_characters(self):
        path = "tabs\tand\n[#]*.md"
        self.write(path, "# Setup\nServer")
        base = self.save()
        self.write(path, "# Setup\nClient\n# Setup\nServer")
        head = self.save()
        data = trace(self.root, path, "setup", base)
        self.assertEqual(data["document"], path)
        self.assertEqual(data["first_change"], head)

    def test_mode_changes_do_not_create_events(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").decode().strip()
        for mode in ("100755", "100644"):
            self.run_git("update-index", "--cacheinfo", mode, oid, "guide.md")
            self.run_git("commit", "-qm", "Permissions")
        data = trace(self.root, "guide.md", "setup", self.first)
        self.assertEqual(data["commits_checked"], 3)
        self.assertIsNone(data["first_change"])
        self.assertEqual(len(data["events"]), 1)

    def test_direct_marker_survives_reordering_and_edits(self):
        base = self.change('# Setup\n\n<a id="server-setup"></a>\nStart this server.')
        self.change('# Setup\nClient\n# Install\n<a name="server-setup"></a>\nNew directions.')
        data = trace(self.root, "guide.md", "#server%2Dsetup", base)
        self.assertIsNone(data["first_change"])
        self.assertEqual(data["address_kind"], "marker")
        self.assertEqual(data["match"], "explicit_anchor")
        self.assertEqual([row["landing_line"] for row in data["events"]], [3, 4])
        self.assertEqual(self.cli("guide.md", "server-setup", base).returncode, 0)

    def test_marker_conflict_and_recovery(self):
        server = '<a id="server"></a>'
        client = '<a id="client"></a>'
        original = f"# Setup\n{server}\nRun server\n# Setup\n{client}\nOpen client"
        base = self.change(original)
        moved = self.change(f"# Setup\n{server}\nOpen client\n# Setup\n{client}\nRun server")
        self.change(original)
        result = self.cli("guide.md", "server", base, "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn("Run server", result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["first_change"], moved)
        self.assertEqual([r["status"] for r in data["events"]], ["same", "conflict", "same"])
        self.assertEqual(data["events"][1], dict(commit=moved, status="conflict", landing_line=2,
                                                 matched_line=4, matched_anchor="client"))
        self.assertIn("review #client", self.cli("guide.md", "server", base).stdout)

    def test_marker_with_setext_and_blank_lines(self):
        base = self.change('Setup\n=====\n\n<a name="topic"></a>\n\nOld text')
        self.change('Setup\n=====\n\n<a name="topic"></a>\nOther\n\n# Setup\nOld text')
        data = trace(self.root, "guide.md", "topic", base)
        self.assertEqual(data["events"][1]["status"], "conflict")
        self.assertEqual(data["events"][1]["landing_line"], 4)
        self.assertEqual(data["events"][1]["matched_anchor"], "setup-1")

    def test_check_heading_against_marker_across_history(self):
        server, client = '<a id="server"></a>', '<a id="client"></a>'
        base = self.change(f"# Setup\n{server}\nStart server\n# Setup\n{client}\nConnect client")
        moved = self.change(f"# Setup\n{server}\nConnect client\n# Setup\n{client}\nStart server")
        restored = self.change(f"# Setup\n{client}\nStart server\n# Setup\n{server}\nConnect client")
        self.assertEqual(trace(self.root, "guide.md", "setup", base)["first_change"], restored)
        result = self.cli("guide.md", "setup", base, "--check-markers", "--summary", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn("Start server", result.stdout)
        data = json.loads(result.stdout)
        self.assertEqual(data["first_change"], moved)
        self.assertEqual(data["summary"]["intervals"][0]["next_same"], restored)
        self.assertEqual([e["status"] for e in data["events"]], ["same", "moved", "same"])
        self.assertEqual(data["events"][1], dict(commit=moved, status="moved", landing_line=1,
                                                 matched_line=4, matched_anchor="setup-1",
                                                 match="heading_marker_conflict"))
        self.assertEqual(data["events"][2]["matched_anchor"], "setup")
        self.assertIn("marker disagrees", self.cli("guide.md", "setup", base, "--check-markers").stdout)

    def test_check_heading_does_not_guess_an_ambiguous_or_missing_marker(self):
        base = self.change('# Setup\n<a id="origin"></a>\nOriginal')
        self.change('# Setup\n<a id="origin"></a>\nOther\n<a id="setup-1"></a>\n# Setup\nOriginal')
        self.change('# Setup\nOther\n# Setup\nOriginal')
        data = trace(self.root, "guide.md", "setup", base, check_markers=True)
        for event in data["events"][1:]:
            self.assertEqual(event["status"], "unverified")
            self.assertEqual(event["landing_line"], 1)
            self.assertNotIn("matched_anchor", event)

    def test_marker_does_not_guess_from_repeated_or_empty_prose(self):
        marker = '# Setup\n<a id="point"></a>\n'
        for original, revised in (("Shared\n# Setup\nShared", "New\n# Setup\nShared"),
                                  ("Shared", "New\n# Setup\nShared\n# Setup\nShared"),
                                  ("", "New\n# Setup\n")):
            base = self.change(marker + original)
            self.change(marker + revised)
            self.assertIsNone(trace(self.root, "guide.md", "point", base)["first_change"])

    def test_conflict_without_safe_replacement(self):
        base = self.change('# Setup\n<a id="origin"></a>\nOriginal')
        self.change('# Setup\n<a id="origin"></a>\nOther\n<a id="setup-1"></a>\n# Setup\nOriginal')
        data = trace(self.root, "guide.md", "origin", base)
        self.assertEqual(data["events"][1]["status"], "conflict")
        self.assertNotIn("matched_anchor", data["events"][1])

    def test_missing_duplicate_and_generated_takeover_of_marker(self):
        original = '# Setup\n<a id="server"></a>\nLaunch'
        base = self.change(original)
        lost = self.change("# Setup\nLaunch")
        self.change(original + '\n# More\n<a id="server"></a>\nMore')
        self.change("# Server\nLaunch")
        self.change(original)
        data = trace(self.root, "guide.md", "server", base)
        self.assertEqual(data["first_change"], lost)
        self.assertEqual([e["status"] for e in data["events"]],
                         ["same", "unverified", "unverified", "unverified", "same"])
        self.assertEqual(data["events"][3]["landing_line"], 1)

    def test_duplicate_marker_invalid_at_base(self):
        base = self.change('# Setup\n<a id="topic"></a>\nOne\n# Other\n<a id="topic"></a>\nTwo')
        self.assertEqual(self.cli("guide.md", "topic", base).returncode, 2)

    def test_marker_in_example_is_not_a_target(self):
        base = self.change('# Setup\n~~~html\n<a id="topic"></a>\n~~~')
        self.assertEqual(self.cli("guide.md", "topic", base).returncode, 2)

    def test_fixed_head_excludes_later_commits(self):
        self.change("# Setup\nEdited")
        result = self.cli("guide.md", "setup", self.first, self.first, "--format", "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["commits_checked"], 1)


if __name__ == "__main__":
    unittest.main()
