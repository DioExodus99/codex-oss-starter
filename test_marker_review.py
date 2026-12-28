"""Check links that keep their address while the text below a marker changes."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from review_docs import finding_line, review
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

    def test_image_description_cannot_disable_a_real_marker_conflict(self):
        badge = '![<a id="server"></a>][badge]\n\n[badge]: icon.png\n\n'
        for path in (self.old, self.new):
            (path / "icon.png").touch()
        (self.old / "guide.md").write_text(badge + self.original)
        report = self.inspect(badge + self.swapped)
        self.assertEqual((report["previous_problems"], report["current_problems"]), (0, 0))
        warning, = report["possible_retargets"]
        self.assertEqual(warning["evidence"]["match"], "marker_conflict")
        self.assertEqual(warning["suggested_anchor"], "client")

    def heading_links(self):
        for path in (self.old, self.new):
            (path / "index.md").write_text("[Server](guide.md#setup) [Client](guide.md#setup-1)")

    def test_headings_and_direct_marker_use_different_destinations(self):
        self.heading_links()
        saved = self.old.parent / "saved.txt"
        saved.write_text("guide.md#server")
        result = self.inspect(self.swapped, bookmarks=saved, follow_edits=True)
        self.assertFalse(result["introduced"])
        by_target = {item["target"]: item for item in result["possible_retargets"]}
        self.assertEqual({key: item["suggested_anchor"] for key, item in by_target.items()},
                         {"guide.md#server": "client", "guide.md#setup": "setup-1",
                          "guide.md#setup-1": "setup"})
        first = by_target["guide.md#setup"]
        self.assertEqual(first["evidence"], dict(match="heading_marker_conflict", before_line=1,
                                                 landing_line=1, matched_line=4))
        self.assertIn("marker conflict", finding_line(first))
        self.assertEqual(by_target["guide.md#server"]["evidence"]["landing_line"], 2)
        self.assertFalse(review(self.old, self.new)["possible_retargets"])

    def test_swapping_only_markers_does_not_move_heading_links(self):
        self.heading_links()
        moved = self.inspect(self.other + "\n" + self.first)["possible_retargets"]
        self.assertEqual([item["suggested_anchor"] for item in moved], ["server", "client"])
        markers_only = self.first.replace("server", "client") + "\n" + self.other.replace("client", "server")
        self.assertFalse(self.inspect(markers_only)["possible_retargets"])
        self.assertEqual(len(review(self.old, self.new)["possible_retargets"]), 2)

    def test_repairs_can_switch_between_marker_and_heading(self):
        (self.old / "index.md").write_text("[Server](guide.md#server) [Client](guide.md#setup-1)")
        (self.new / "index.md").write_text("[Server](guide.md#setup-1) [Client](guide.md#server)")
        self.assertFalse(self.inspect(self.swapped)["possible_retargets"])
        (self.new / "index.md").write_text("[Server](guide.md#setup-1) [Client](guide.md#setup-1)")
        stale, = self.inspect(self.swapped)["possible_retargets"]
        self.assertEqual((stale["link_position"], stale["suggested_anchor"]), (2, "setup"))

    def test_repaired_heading_link_and_saved_old_address(self):
        self.heading_links()
        (self.new / "index.md").write_text("[Server](guide.md#setup-1) [Client](guide.md#setup-1)")
        saved = self.old.parent / "saved.txt"
        saved.write_text("guide.md#setup")
        result = self.inspect(self.swapped, bookmarks=saved)
        self.assertCountEqual([(r["source"], r.get("link_position"), r["suggested_anchor"])
                               for r in result["possible_retargets"]],
                              [("<bookmarks>", None, "setup-1"), ("index.md", 2, "setup")])

    def test_marker_link_switched_to_heading_after_rename(self):
        (self.old / "guide.md").write_text(self.original.replace("# Setup", "# Intro", 1))
        (self.old / "index.md").write_text("[Server](guide.md#server) [Client](guide.md#setup)")
        (self.new / "index.md").write_text("[Server](guide.md#setup) [Client](guide.md#setup-1)")
        self.assertFalse(self.inspect(self.original)["possible_retargets"])

    def test_do_not_follow_conflicting_marker_to_ambiguous_replacement(self):
        text = ('# Setup\n<a id="client"></a>\nClient\n<a id="setup-2"></a>\n'
                '# Setup\n<a id="server"></a>\nNew\n# Setup\nServer')
        for path in (self.old, self.new):
            (path / "index.md").write_text("[Server](guide.md#setup)")
        self.assertFalse(self.inspect(text)["possible_retargets"])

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

    def test_staged_heading_conflict_ignores_unstaged_repair(self):
        original = (BEFORE / "index.md").read_text()
        self.write("index.md", "[Server](guide.md#setup)")
        self.write("guide.md", original)
        base = self.save()
        self.write("guide.md", (AFTER / "index.md").read_text())
        self.run_git("add", "guide.md")
        self.write("guide.md", original)
        html = self.root.parent / "comparison.html"
        options = ["--check-markers", "--format", "json"]
        staged = self.cli("--staged", *options, "--html", str(html))
        self.assertEqual(staged.returncode, 1, staged.stderr)
        page = html.read_text(encoding="utf-8")
        self.assertIn("The marker and its original text disagree", page)
        self.assertIn("#setup-1", page)
        self.assertEqual(page.count("Anchor to review</dt>"), 2)
        self.assertNotIn("Select destination", page)
        self.run_git("commit", "-qm", "Swap only the instructions")
        committed = self.cli(base, "HEAD", *options)
        self.assertEqual(committed.returncode, 1, committed.stderr)
        expected = json.loads(staged.stdout)["possible_retargets"]
        self.assertEqual(expected, json.loads(committed.stdout)["possible_retargets"])
        self.assertEqual(len(expected), 2)  # The guide itself also links to #server.
        warning, = (item for item in expected if item["source"] == "index.md")
        self.assertEqual(warning["suggested_anchor"], "setup-1")
        self.assertEqual(warning["evidence"], dict(match="heading_marker_conflict", before_line=3,
                                                   landing_line=3, matched_line=7))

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
