import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from review_docs import markdown_report


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.before = Path(tmp.name) / "before"
        self.after = Path(tmp.name) / "after"
        for folder in (self.before, self.after):
            folder.mkdir()
            (folder / "index.md").write_text("[old](old.md)")

    def cli(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("review_docs.py")),
                               self.before, self.after, *args], text=True, capture_output=True)

    def test_duplicate_address_reports_the_correct_link_in_each_format(self):
        (self.before / "guide.md").write_text("# Go\nA\n# Go\nB")
        (self.after / "guide.md").write_text("# Go\nB\n# Go\nA")
        (self.before / "index.md").write_text("[A](guide.md#go) [B](guide.md#go-1)")
        (self.after / "index.md").write_text("[A](guide.md#go) [B](guide.md#go)")
        path = self.before.parent / "row.html"
        result = self.cli("--html", path, "--explain")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("index.md:1 (link 1): check guide.md#go", result.stdout)
        self.assertIn("index.md · line 1 · link 1", path.read_text(encoding="utf-8"))
        self.assertIn('data-position="1"', path.read_text(encoding="utf-8"))
        self.assertIn("index.md:1 (link 1)", self.cli("--format", "markdown").stdout)
        warning, = json.loads(self.cli("--format", "json").stdout)["possible_retargets"]
        self.assertEqual(warning["link_position"], 1)
        self.assertEqual(warning["suggested_anchor"], "go-1")

    def test_padded_html_link_keeps_original_spelling_and_reports_section_move(self):
        from dashboard import render_review
        from review_docs import review

        for folder, content in ((self.before, "A\n# Go\nB"), (self.after, "B\n# Go\nA")):
            (folder / "guide.md").write_text("# Go\n" + content)
            (folder / "index.md").write_text('<a href=" guide.md#go ">Follow A</a>')
        result = review(self.before, self.after, explain=True)
        warning, = result["possible_retargets"]
        self.assertEqual(warning["target"], " guide.md#go ")
        self.assertEqual(result["current_problems"], 0)
        self.assertIn("Suggested destination</dt><dd><code>guide.md#go-1</code>", render_review(result))

    def test_selectable_move_preserves_relative_destination_when_pasted(self):
        from html import unescape
        from check_links import scan
        from dashboard import render_review
        from review_docs import review

        for folder in (self.before, self.after):
            (folder / "docs").mkdir()
            (folder / "index.md").unlink()
        for raw, expected in [
            ("../API%20guide.md?v=2&lang=en#setup", "../API%20guide.md?v=2&lang=en#setup-1"),
            ("<../API guide.md#setup>", "../API%20guide.md#setup-1"),
        ]:
            with self.subTest(raw=raw):
                for folder, text in ((self.before, ("Server", "Client")), (self.after, ("Client", "Server"))):
                    (folder / "API guide.md").write_text("# Setup\n{}\n# Setup\n{}".format(*text))
                    (folder / "docs/start.md").write_text(f"[Go]({raw})")
                result = review(self.before, self.after, explain=True)
                page = render_review(result)
                self.assertIn('data-location="docs/start.md:1"', page)
                self.assertIn("Select destination", page)
                field = page.split("Suggested destination</dt><dd><code>", 1)[1].split("</code>", 1)[0]
                self.assertEqual(unescape(field), expected)
                (self.after / "docs/start.md").write_text(f"[Go]({unescape(field)})")
                links = []
                _, errors = scan(self.after, anchors=True, on_valid_anchor=lambda *args: links.append(args))
                self.assertEqual(errors, [])
                self.assertEqual(links, [("docs/start.md", 1, expected,
                                          (self.after / "API guide.md").resolve(), "setup-1")])
                self.assertFalse(review(self.before, self.after)["possible_retargets"])

    def test_move_with_unpasteable_query_or_external_bookmark_keeps_anchor_only(self):
        from dashboard import render_review
        from review_docs import review

        bookmarks = self.before.parent / "saved.txt"
        bookmarks.write_text("guide.md#setup")
        for folder, body in ((self.before, "A\n# Setup\nB"), (self.after, "B\n# Setup\nA")):
            (folder / "guide.md").write_text("# Setup\n" + body)
            (folder / "index.md").write_text(r"[Go](guide.md?v=2\)#setup)")
        page = render_review(review(self.before, self.after, bookmarks=bookmarks))
        self.assertEqual(page.count("Anchor to review</dt><dd><code>#setup-1</code>"), 2)
        self.assertNotIn("Select destination", page)

    def test_clean_summary(self):
        result = self.cli("--format", "markdown")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("New problems (0)", result.stdout)
        self.assertIn("Possible section moves (0)", result.stdout)

    def test_carryover_count_in_text_and_markdown_without_old_targets(self):
        for fmt in ("text", "markdown"):
            result = self.cli("--format", fmt)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Earlier problems still present: 1.", result.stdout)
            self.assertNotIn("old.md", result.stdout)
        (self.after / "index.md").write_text("[old](old.md) [new](new.md)")
        for fmt in ("text", "markdown"):
            result = self.cli("--format", fmt)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("Earlier problems still present: 1.", result.stdout)
            self.assertIn("new.md", result.stdout)
            self.assertNotIn("old.md", result.stdout)

    def test_no_carryover_message_when_all_old_links_are_gone(self):
        for content in ("# Clean", "[new](new.md)"):
            (self.after / "index.md").write_text(content)
            for fmt in ("text", "markdown"):
                result = self.cli("--format", fmt, "--fail-on", "never")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("Earlier problems", result.stdout)

    def test_failure_policy_preserves_json(self):
        (self.after / "index.md").write_text("[new](new.md)")
        strict = self.cli("--format", "json", "--fail-on", "new")
        advisory = self.cli("--format", "json", "--fail-on", "never")
        self.assertEqual(strict.returncode, 1)
        self.assertEqual(advisory.returncode, 0)
        self.assertEqual(strict.stdout, advisory.stdout)
        self.assertEqual(json.loads(advisory.stdout)["introduced"][0]["target"], "new.md")

    def test_html_distinguishes_existing_problems_from_a_clean_snapshot(self):
        path = self.before.parent / "review.html"
        result = self.cli("--html", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        page = path.read_text(encoding="utf-8")
        self.assertIn("No new problems or possible section moves", page)
        self.assertIn("Earlier problems still exist", page)
        self.assertIn("Total problems after the change <b>1</b>", page)
        self.assertNotIn("old.md", page)
        self.assertNotIn('id="results"', page)
        self.assertNotIn('<dialog', page)
        summary = page.split('<textarea id="counts"', 1)[1].split('>', 1)[1].split('</textarea>', 1)[0]
        self.assertIn("Folder comparison", summary)
        self.assertNotIn("git diff --cached", page)
        self.assertIn("New problems: 0", summary)
        self.assertIn("Total problems after the change: 1", summary)
        self.assertIn('id="select-counts" aria-controls="counts"', page)
        self.assertNotIn('id="reset-findings"', page)

    def test_feedback_includes_counts_without_project_or_revision_details(self):
        from dashboard import render_review
        name = "Private&lt;name&gt;\n</textarea><img src=x>"
        problem = dict(source=name, target=name, line=1, reason="missing", suggested_target=name)
        move = dict(source=name, target=name, line=1, document=name, suggested_anchor=name)
        report = dict(before_files=2, after_files=3, no_longer_reported=4, introduced=[problem],
                      possible_retargets=[move], current_problems=5, bookmark_count=6,
                      base_commit="abcde12345abcdef", head_commit="0123456789abcdef")
        for kind, mode in (("commit", "Git comparison"), ("index", "Staged comparison")):
            page = render_review(dict(report, head_kind=kind))
            self.assertEqual("git diff --cached" in page, kind == "index")
            self.assertEqual(page.count("</textarea>"), 2)
            self.assertNotIn("<img", page)
            self.assertIn('id="markdown" aria-label="Markdown for this finding" rows="12" readonly></textarea>', page)
            snippet = page.split('<textarea id="counts"', 1)[1].split('>', 1)[1].split('</textarea>', 1)[0]
            self.assertEqual(snippet.splitlines(), [
                "Codex OSS Starter · " + mode, "New problems: 1", "Possible moves: 1",
                "No longer reported: 4", "Total problems after the change: 5",
                "Saved bookmarks checked: 6", "New problems by type", "- missing: 1",
            ])

    def test_single_explained_move_opens_on_the_evidence_without_section_text(self):
        for folder, bodies in ((self.before, ("Private A", "Private B")),
                               (self.after, ("Private B", "Private A"))):
            (folder / "index.md").write_text("[go](guide.md#go)")
            (folder / "guide.md").write_text("# Go\n{}\n# Go\n{}".format(*bodies))
        path = self.before.parent / "move.html"
        result = self.cli("--explain", "--html", path)
        self.assertEqual(result.returncode, 1, result.stderr)
        page = path.read_text(encoding="utf-8")
        self.assertIn('data-reason="possible section move" data-preview="true" open>', page)
        self.assertIn('Now opens</dt><dd>Line 1</dd>', page)
        self.assertIn('Suggested destination</dt><dd><code>guide.md#go-1</code>', page)
        self.assertIn('Check instead</dt><dd>Line 3</dd>', page)
        self.assertNotIn("Private", page)
        self.assertNotIn('id="repairable"', page)
        basic = path.with_name("basic.html")
        self.assertEqual(self.cli("--html", basic).returncode, 1)
        self.assertNotIn(' open>', basic.read_text(encoding="utf-8"))

    def test_html_and_json_show_the_same_changes_and_keep_exit_policy(self):
        path = self.before.parent / "review.html"
        (self.before / "guide.md").write_text("# Setup\nServer\n# Setup\nClient")
        (self.after / "guide.md").write_text("# Setup\nClient\n# Setup\nServer")
        for root in (self.before, self.after):
            (root / "index.md").write_text("[go](guide.md#setup)")
        (self.after / "broken.md").write_text("[lost](deleted.md)")
        plain = self.cli("--format", "json", "--explain")
        result = self.cli("--html", path, "--format", "json", "--explain", "--fail-on", "never")
        self.assertEqual((plain.returncode, result.returncode), (1, 0), result.stderr)
        self.assertEqual(result.stdout, plain.stdout)
        page = path.read_text(encoding="utf-8")
        self.assertEqual(page.count("<details data-reason="), 2)
        self.assertIn('id="reset-findings"', page)
        self.assertIn('id="repairable"', page)
        self.assertEqual(page.count('data-preview="true"'), 1)
        self.assertNotIn(' open>', page)
        for expected in ("#setup-1", "guide.md#setup", "deleted.md",
                         "Check instead</dt><dd>Line 3", "possible section move"):
            self.assertIn(expected, page)
        self.assertNotIn(str(self.before), page)

    def test_html_errors_do_not_overwrite_files_or_mask_invalid_input(self):
        path = self.before.parent / "kept.html"
        path.write_text("keep me")
        for dest in (path, self.after / "index.md", self.after / "absent" / "x.html"):
            result = self.cli("--html", dest, "--fail-on", "never")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(path.read_text(), "keep me")
        self.assertEqual((self.after / "index.md").read_text(), "[old](old.md)")
        (self.after / "index.md").unlink()
        invalid = self.before.parent / "invalid.html"
        self.assertEqual(self.cli("--html", invalid).returncode, 2)
        self.assertFalse(invalid.exists())

    def test_html_escapes_untrusted_paths_and_suggestions(self):
        from dashboard import render_review
        name = '</summary><img src=x onerror="alert(1)">$mode'
        problem = dict(source=name, line=1, reason="missing", target=name, suggested_target=name)
        move = dict(source="<bookmarks>", line=1, document=name, target=name, suggested_anchor=name)
        page = render_review(dict(before_files=1, after_files=1, no_longer_reported=0,
                                  introduced=[problem], possible_retargets=[move],
                                  current_problems=1, bookmark_count=1))
        self.assertNotIn("<img", page)
        self.assertIn("&lt;bookmarks&gt;", page)
        self.assertNotIn('data-location="</summary>', page)
        self.assertIn('data-location="&lt;bookmarks&gt;:1"', page)
        self.assertIn("&lt;img", page)
        self.assertIn("default-src 'none'", page)
        self.assertIn("--explain", page)
        self.assertEqual(page.count('data-preview="true"'), 2)
        self.assertNotIn('id="repairable"', page)
        self.assertEqual(page.count("</script>"), 1)

    def test_advisory_still_reports_input_errors(self):
        (self.after / "index.md").unlink()
        self.assertEqual(self.cli("--fail-on", "never").returncode, 2)

    def test_share_individual_findings_beyond_the_markdown_limit(self):
        (self.after / "index.md").write_text("".join(f"[x](file{i}.md)\n" for i in range(1, 52)))
        path = self.before.parent / "share.html"
        result = self.cli("--format", "markdown", "--html", path, "--fail-on", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("file51.md", result.stdout)
        page = path.read_text(encoding="utf-8")
        self.assertEqual(page.count('<dialog id="share"'), 1)
        self.assertEqual(page.count('class="share-finding"'), 1)
        self.assertIn('aria-haspopup="dialog" aria-controls="share"', page)
        last = page.split('data-location="index.md:51"', 1)[1].split("</details>", 1)[0]
        self.assertIn("file51.md", last)
        self.assertIn('class="hint"', last)
        self.assertNotIn('navigator.clipboard', page)

    def test_summary_limits_and_cleared_count(self):
        (self.after / "index.md").write_text("".join(f"[x](file{i}.md)\n" for i in range(52)))
        result = self.cli("--format", "markdown", "--fail-on", "new")
        self.assertEqual(result.returncode, 1)
        self.assertIn("No longer reported: 1", result.stdout)
        self.assertIn("New problems (52)", result.stdout)
        self.assertEqual(result.stdout.count("- index.md:"), 50)
        self.assertIn("2 more in this group", result.stdout)

    def test_unusual_names_stay_inside_fence(self):
        item = dict(source="x\n```\r\n## Fake\u202e", line=None, reason="missing", target="x"*800)
        report = markdown_report(dict(before_files=1, after_files=1, no_longer_reported=0,
                                      introduced=[item], possible_retargets=[]))
        self.assertEqual(report.count("```"), 2)
        self.assertNotIn("\n## Fake", report)
        self.assertNotIn("\u202e", report)
        self.assertIn(r"x\n\x60\x60\x60", report)
        self.assertLessEqual(max(map(len, report.splitlines())), 502)
