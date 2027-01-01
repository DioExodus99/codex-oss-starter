"""Check exact Git rename suggestions without applying a repair."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_git
from review_git import review_commits
from trace_section import trace


@unittest.skipUnless(shutil.which("git"), "Git required")
class RenameTests(unittest.TestCase):
    setUp = test_git.GitReviewTests.setUp
    run_git = test_git.GitReviewTests.run_git
    save = test_git.GitReviewTests.save
    write = test_git.GitReviewTests.write
    cli = test_git.GitReviewTests.cli

    def move(self, name="new.md"):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        self.run_git("mv", "--", "guide.md", name)

    def suggestions(self, base=None):
        report = review_commits(self.root, base or self.first, staged=True, find_renames=True)
        return [item.get("suggested_target") for item in report["introduced"]]

    def test_staged_rename_resolves_padded_html_path(self):
        self.write("index.md", '<a href=" guide.md ">Setup</a>')
        base = self.save()
        self.move()
        self.assertEqual(self.suggestions(base), ["new.md"])

    def test_staged_html_rename_keeps_query_parameter_names(self):
        self.write("index.md", '<a href="guide.md?lang=en&copy=1#setup">Setup</a>')
        base = self.save()
        self.move()
        self.assertEqual(self.suggestions(base), ["new.md?lang=en&copy=1#setup"])

    def test_html_shows_staged_rename_without_modifying_index(self):
        self.move("manual/guide one.md")
        self.write("manual/guide one.md", "Unstaged change")
        original = (self.root / ".git/index").read_bytes()
        path = self.root.parent / "changes.html"
        result = self.cli("--staged", "--find-renames", "--html", path, "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        html = path.read_text(encoding="utf-8")
        self.assertIn(self.first[:12] + " → Staged changes", html)
        self.assertIn("manual/guide%20one.md#setup", html)
        self.assertEqual(json.loads(result.stdout)["head_kind"], "index")
        self.assertEqual((self.root / ".git/index").read_bytes(), original)

    def test_missing_is_still_a_failure_and_default_report_is_unchanged(self):
        self.move("manual/guide one.md")
        self.write("manual/guide one.md", "Incomplete unstaged changes")
        previous = (self.root / ".git/index").read_bytes()
        ordinary = self.cli("--staged", "--format", "json")
        self.assertNotIn("suggested_target", ordinary.stdout)
        report = self.cli("--staged", "--find-renames", "--format", "json", "--fail-on", "new")
        self.assertEqual(report.returncode, 1, report.stderr)
        item, = json.loads(report.stdout)["introduced"]
        self.assertEqual(item["reason"], "missing")
        self.assertEqual(item.pop("suggested_target"), "manual/guide%20one.md#setup")
        self.assertEqual(item, json.loads(ordinary.stdout)["introduced"][0])
        text = self.cli("--staged", "--find-renames", "--format", "markdown")
        self.assertIn("review manual/guide%20one.md#setup, identical Markdown file", text.stdout)
        self.assertEqual((self.root / ".git/index").read_bytes(), previous)
        self.assertEqual((self.root / "manual/guide one.md").read_text(), "Incomplete unstaged changes")

    def test_nested_sources_queries_percent_encoded_destinations_and_root_links(self):
        (self.root / "docs").mkdir()
        self.write("index.md", "[Server](/guide.md?print=1#setup)")
        self.write("docs/links.md", "[Client](../guide.md#setup-1)\n[All](../guide.md)")
        base = self.save()
        self.move("new/Café 50% (1)#.MD")
        revised = self.save()
        report = review_commits(self.root, base, revised, find_renames=True)
        path = "new/Caf%C3%A9%2050%25%20%281%29%23.MD"
        self.assertCountEqual([item["suggested_target"] for item in report["introduced"]],
                              ["../" + path + "#setup-1", "../" + path, "/" + path + "?print=1#setup"])

    def test_skip_rename_if_pasting_would_truncate_query_and_drop_anchor(self):
        self.write("index.md", r"[Go](guide.md?print=1\)#setup)")
        base = self.save()
        self.move()
        self.assertEqual(self.suggestions(base), [None])

    def test_copyable_rename_for_escaped_anchor(self):
        self.write("guide.md", '<a id="setup)"></a>')
        self.write("index.md", r"[Go](guide.md?print=1#setup\))")
        base = self.save()
        self.move()
        self.assertEqual(self.suggestions(base), ["new.md?print=1#setup%29"])

    def test_no_suggestion_for_broken_fragment(self):
        self.write("index.md", "[Wrong](guide.md#unknown)")
        base = self.save()
        self.move()
        self.assertEqual(self.suggestions(base), [None])

    def test_skip_unreadable_anchor_destination(self):
        (self.root / "guide.md").write_bytes(b"# Setup\n\xff")
        base = self.save()
        self.move()
        data = review_commits(self.root, base, staged=True, find_renames=True)
        self.assertIn("missing", [entry["reason"] for entry in data["introduced"]])
        self.assertTrue(all("suggested_target" not in item for item in data["introduced"]))

    def test_bookmark_survives_as_an_explicit_finding(self):
        saved = self.root.parent / "saved.txt"
        saved.write_text("guide.md#setup-1")
        self.move()
        report = review_commits(self.root, self.first, staged=True, bookmarks=saved, find_renames=True)
        self.assertEqual({item["source"]: item["suggested_target"] for item in report["introduced"]},
                         {"index.md": "new.md#setup", "<bookmarks>": "new.md#setup-1"})

    def test_directory_at_old_path_does_not_hide_a_moved_section(self):
        saved = self.root.parent / "saved.txt"
        saved.write_text("guide.md#setup-1")
        self.move("manual/quick start.md")
        (self.root / "guide.md").mkdir()
        self.write("guide.md/data.txt", "Only an asset in the index")
        self.run_git("add", "-A")
        options = dict(bookmarks=saved, find_renames=True)
        self.write("guide.md/index.md", "A Markdown child in the next commit")
        staged = review_commits(self.root, self.first, staged=True, **options)
        committed = review_commits(self.root, self.first, self.save(), **options)
        for report in (staged, committed):
            self.assertEqual([(i["source"], i["reason"], i.get("suggested_target"))
                              for i in report["introduced"]], [
                ("index.md", "expected Markdown file", "manual/quick%20start.md#setup"),
                ("<bookmarks>", "expected Markdown file", "manual/quick%20start.md#setup-1")])

    def test_no_suggestion_for_edited_document(self):
        self.move()
        self.write("new.md", "# Setup\nEdited")
        self.run_git("add", "new.md")
        self.assertEqual(self.suggestions(), [None])

    def test_no_suggestion_for_existing_path(self):
        self.write("new.md", "Other")
        base = self.save()
        self.run_git("rm", "-q", "new.md")
        self.move()
        self.assertEqual(self.suggestions(base), [None])

    def test_duplicate_content_in_source_snapshot(self):
        self.write("duplicate.md", (self.root / "guide.md").read_text())
        base = self.save()
        self.run_git("rm", "-q", "duplicate.md")
        self.move()
        self.assertEqual(self.suggestions(base), [None])

    def test_duplicate_content_in_destination_snapshot(self):
        self.move()
        self.write("duplicate.md", (self.root / "new.md").read_text())
        self.run_git("add", "duplicate.md")
        self.assertEqual(self.suggestions(), [None])
        self.save()
        event = trace(self.root, "guide.md", "setup", self.first, find_renames=True)["events"][-1]
        self.assertNotIn("suggested_document", event)

    def test_no_suggestion_for_ignored_or_non_markdown_destination(self):
        self.move("node_modules/new.md")
        self.assertEqual(self.suggestions(), [None])
        self.run_git("mv", "node_modules/new.md", "new.txt")
        self.assertEqual(self.suggestions(), [None])

    def test_trace_marks_original_unavailable_and_can_see_it_return(self):
        self.move("chapter/changed guide.md")
        moved = self.save()
        self.run_git("mv", "chapter/changed guide.md", "guide.md")
        self.save()
        ordinary = trace(self.root, "guide.md", "setup", self.first)
        self.assertNotIn("suggested_document", ordinary["events"][1])
        data = trace(self.root, "guide.md", "setup", self.first, find_renames=True)
        self.assertEqual(data["first_change"], moved)
        self.assertEqual([item["status"] for item in data["events"]], ["same", "unavailable", "same"])
        self.assertEqual(data["events"][1]["suggested_document"], "chapter/changed guide.md")
        cli = subprocess.run([sys.executable, Path(__file__).with_name("trace_section.py"),
                              "--repo", self.root, "guide.md", "setup", self.first, "--find-renames"],
                             text=True, capture_output=True)
        self.assertEqual(cli.returncode, 1, cli.stderr)
        self.assertIn('identical file at "chapter/changed guide.md"', cli.stdout)

    def test_trace_compares_the_last_version_before_removal(self):
        self.write("guide.md", "# Setup\nRedrafted")
        self.save()
        self.move()
        self.save()
        events = trace(self.root, "guide.md", "setup", self.first, find_renames=True)["events"]
        self.assertEqual(events[1]["status"], "unverified")
        self.assertEqual(events[2]["suggested_document"], "new.md")

    def test_trace_only_suggests_at_first_disappearance(self):
        self.move()
        self.save()
        self.run_git("mv", "new.md", "guide.md")
        self.save()
        self.move("different.md")
        self.save()
        events = trace(self.root, "guide.md", "setup", self.first, find_renames=True)["events"]
        self.assertEqual(events[1]["suggested_document"], "new.md")
        self.assertNotIn("suggested_document", events[3])
