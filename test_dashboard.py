"""Offline report generation, escaping and CLI compatibility."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from build_tool import bundle
from check_links import Finding, anchor_counts
from dashboard import render, scan_report, suggested_id
from unittest.mock import patch


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "index.html"

    def run_report(self, status, *args, archive=False):
        program = Path(__file__).resolve().parent
        if archive:
            program = self.root / "docs.pyz"
            program.write_bytes(bundle())
        result = subprocess.run([sys.executable, "-I", program, "dashboard", *args,
                                 "--output", self.out], cwd=self.root, capture_output=True,
                                text=True, timeout=15)
        self.assertEqual(result.returncode, status, result.stderr)
        return result

    def test_demo_from_archive(self):
        result = self.run_report(0, "--demo", archive=True)
        page = self.out.read_text(encoding="utf-8")
        self.assertEqual(result.stdout.splitlines(), [
            f'Offline report: "{self.out}".',
            "Markdown files: 4. Findings: 5.",
        ])
        self.assertIn("Synthetic demo", page)
        self.assertEqual(page.count("<details data-reason="), 5)
        self.assertIn("Pages with no incoming links", page)
        self.assertIn("ambiguous anchor", page)
        self.assertIn("Try this offline demo", page)
        self.assertIn("Next: scan your project", page)
        args = "dashboard ../my-project --preview --map --output repairs.html"
        for command in ("python .", "python docs.pyz"):
            self.assertIn(f"<code>{command} {args}</code>", page)
        self.assertIn("Get the reviewer on GitHub", page)
        self.assertIn('id="repairable"', page)
        self.assertIn("Showing first 20 matches", page)
        self.assertNotIn(str(self.root), page)

    def test_portable_demo_command_runs_without_the_source_folder(self):
        self.run_report(0, "--demo", archive=True)
        demo = self.out.read_text(encoding="utf-8")
        args = demo.split("<code>python docs.pyz ", 1)[1].split("</code>", 1)[0].split()
        args[args.index("../my-project")] = "my project"
        project = self.root / "my project"
        project.mkdir()
        (project / "guide.md").write_text("[Read](missing.md)")
        result = subprocess.run([sys.executable, "-I", "docs.pyz", *args], cwd=self.root,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stderr)
        scan = (self.root / "repairs.html").read_text(encoding="utf-8")
        self.assertIn("missing.md", scan)
        self.assertNotIn("github.com/DioExodus99", scan)
        self.assertNotIn("Try this offline demo", scan)

    def test_file_with_trailing_slash_gets_a_path_hint(self):
        (self.root / "index.md").write_text("[read](index.md/#start)\n\n# Start")
        self.run_report(1, ".", "--preview")
        page = self.out.read_text(encoding="utf-8")
        self.assertIn("not a directory", page)
        self.assertIn("trailing slash", page)
        self.assertNotIn('class="preview"', page)

    def test_preview_keeps_encoded_path_and_query_without_editing(self):
        page = self.root / "index.md"
        target = self.root / "my guide.md"
        page.write_text("[A](my%20guide.md?v=2&lang=en#instal)")
        target.write_text("## Install")
        original = (page.read_bytes(), target.read_bytes())
        self.run_report(1, ".", "--map", "--preview", archive=True)
        report = self.out.read_text(encoding="utf-8")
        self.assertIn("my%20guide.md?v=2&amp;lang=en#install</code>", report)
        self.assertIn("my%20guide.md?v=2&amp;lang=en#instal</code>", report)
        self.assertIn("Matching heading</dt><dd><code>Install · line 1</code>", report)
        self.assertEqual(original, (page.read_bytes(), target.read_bytes()))
        self.out.unlink()
        self.run_report(1, ".")
        self.assertNotIn("Suggested destination", self.out.read_text(encoding="utf-8"))

    def test_pasted_preview_reaches_the_same_file_and_one_verified_heading(self):
        from check_links import scan

        page = self.root / "index.md"
        for name, target in [
            ("guide).md", r"guide\).md?v=2&lang=en#instal"),
            ("guide(.md", r"guide\(.md#instal"),
            ("guide (1).md", "<guide (1).md#instal>"),
            ("guide&amp;.md", "guide&amp;amp;.md#instal"),
            ("guide one).md", r"guide%20one\).md#instal"),
        ]:
            with self.subTest(target=target):
                guide = self.root / name
                guide.write_text("## Install")
                page.write_text(f"[Read]({target})")
                previews = {}
                _, (issue,), _ = scan_report(self.root, True, previews)
                proposal = previews[issue].destination
                page.write_text(f"[Read]({proposal})")
                verified = []
                _, errors = scan(self.root, anchors=True, on_valid_anchor=lambda *args: verified.append(args))
                self.assertEqual(errors, [])
                self.assertEqual(verified, [("index.md", 1, proposal, guide.resolve(), "install")])

    def test_preview_uses_unpadded_html_destination(self):
        (self.root / "guide.md").write_text("# Install")
        (self.root / "index.md").write_text('<a href=" guide.md?lang=en#instal ">Install</a>')
        previews = {}
        _, (issue,), _ = scan_report(self.root, True, previews)
        self.assertEqual(issue.target, " guide.md?lang=en#instal ")
        self.assertEqual(previews[issue].destination, "guide.md?lang=en#install")

    def test_preview_skips_a_query_that_would_close_the_link(self):
        (self.root / "guide.md").write_text("## Install")
        (self.root / "index.md").write_text(r"[Read](guide.md?v=2\)#instal)")
        previews = {}
        _, (issue,), _ = scan_report(self.root, False, previews)
        self.assertEqual(issue.reason, "missing anchor")
        self.assertEqual(previews, {})

    def test_heading_preview_leaves_out_editor_comments(self):
        (self.root / "guide.md").write_text("## Install<!-- internal note -->\n\n[use](#instal)")
        self.run_report(1, ".", "--preview", archive=True)
        page = self.out.read_text(encoding="utf-8")
        self.assertIn("Install · line 1", page)
        self.assertIn("#install</code>", page)
        self.assertNotIn("internal note", page)

    def test_searchable_preview_separates_line_number_and_target(self):
        (self.root / "index.md").write_text("[Help](2fa.md#instal)")
        (self.root / "2fa.md").write_text("## Install")
        self.run_report(1, ".", "--preview", archive=True)
        page = self.out.read_text(encoding="utf-8")
        self.assertIn("File, file:line, target or suggestion", page)
        self.assertIn('data-location="index.md:1"', page)
        self.assertIn("index.md · line 1\n<code>2fa.md#instal</code>", page)
        self.assertIn("Matching heading</dt><dd><code>Install · line 1</code>", page)
        self.assertIn("Suggested destination</dt><dd><code>2fa.md#install</code>", page)

    def test_heading_preview_uses_link_label(self):
        (self.root / "guide.md").write_text(
            "## [Install][ref]\n\n[use](#instal)\n\n[ref]: guide.md")
        self.run_report(1, ".", "--preview", archive=True)
        page = self.out.read_text(encoding="utf-8")
        self.assertIn("Install · line 1", page)
        self.assertIn("#install</code>", page)
        self.assertNotIn("[Install][ref]", page)

    def test_only_clear_unique_ids(self):
        self.assertIsNone(suggested_id("setup", {"setup-a": 1, "setup-b": 1}))
        self.assertIsNone(suggested_id("instal", {"install": 2}))
        self.assertIsNone(suggested_id("abc", {"help": 1}))
        self.assertIsNone(suggested_id("id", {"ids": 1}))
        self.assertEqual(suggested_id("install", {"quick-install": 1}), "quick-install")

    def test_preview_requires_word_overlap_or_same_typo_boundaries(self):
        clear = {
            "instal": "install",
            "instalation": "installation",
            "quik-start": "quick-start",
            "caf-guide": "café-guide",
            "api-referance": "api-reference",
            "quick-install": "install",
        }
        confusable = {
            "server": "observer",
            "config": "conflict",
            "cache": "catch",
            "install": "uninstall",
            "model": "module",
        }
        for fragment, candidate in clear.items():
            with self.subTest(fragment=fragment):
                self.assertEqual(suggested_id(fragment, {candidate: 1}), candidate)
        for fragment, candidate in confusable.items():
            with self.subTest(fragment=fragment):
                self.assertIsNone(suggested_id(fragment, {candidate: 1}))

    def test_preview_preserves_versions_ordinals_and_different_actions(self):
        misleading = [
            ("api-v2", "api-v1"), ("setup-2", "setup-1"), ("setup-1", "setup"),
            ("python-310", "python-311"), ("oauth2-setup", "oauth-setup"),
            ("disable-cache", "enable-cache"), ("install-app", "uninstall-app"),
            ("server-api-start", "server-api-stop"), ("update-profile", "delete-profile"),
            ("start-server", "restart-server"),
        ]
        for fragment, candidate in misleading:
            with self.subTest(fragment=fragment):
                self.assertIsNone(suggested_id(fragment, {candidate: 1}))
        for fragment, candidate in [("api-v2-instal", "api-v2-install"),
                                    ("setup-start", "setup-quick-start"),
                                    ("user_quik_start", "user-quick-start"),
                                    ("macos-instal-v3", "macos-install-v3")]:
            with self.subTest(fragment=fragment):
                self.assertEqual(suggested_id(fragment, {candidate: 1}), candidate)

    def test_preview_keeps_warning_when_targeting_a_different_version(self):
        (self.root / "guide.md").write_text("# API v1\n\n[use v2](#api-v%32)")
        self.run_report(1, ".", "--preview", archive=True)
        html = self.out.read_text(encoding="utf-8")
        self.assertIn('data-reason="missing anchor"', html)
        self.assertIn("#api-v%32", html)
        self.assertIn("No clear replacement", html)
        self.assertNotIn("Suggested destination", html)

    def test_preview_ranks_same_version_before_close_ties(self):
        (self.root / "index.md").write_text("[help](api.md#api-v%32-instal)")
        (self.root / "api.md").write_text("## API v1 install\n## API v2 install\n## API v3 install")
        self.run_report(1, ".", "--preview", archive=True)
        page = self.out.read_text(encoding="utf-8")
        self.assertIn('data-reason="missing anchor"', page)
        self.assertIn("api.md#api-v%32-instal</code>", page)
        self.assertIn("api.md#api-v2-install</code>", page)
        self.assertIn("API v2 install · line 2", page)
        self.assertNotIn("api.md#api-v1-install", page)

    def test_other_versions_do_not_weaken_ambiguity_checks(self):
        for competing in ({"api-v2-install": 2}, {"api-v2-installs": 1},
                          {"api-v2-install-1": 1}):
            counts = {"api-v1-install": 1, "api-v2-install": 1, **competing}
            with self.subTest(counts=counts):
                self.assertIsNone(suggested_id("api-v2-instal", counts))

    def test_numbered_previews_index_each_page_once_and_keep_all_findings(self):
        import re

        size = 120
        page = self.root / "index.md"
        links = [f"[Read](api.md#error-{i}-respons)" for i in range(size)]
        page.write_text("\n".join(links + ["[Other](other.md#error-1-respons)"]))
        api = self.root / "api.md"
        api.write_text("\n".join(f"## Error {i} response" for i in range(size)))
        (self.root / "other.md").write_text("## Error 2 response")
        previews = {}
        with patch("dashboard.re.findall", wraps=re.findall) as find:
            _, issues, _ = scan_report(self.root, False, previews)
        self.assertEqual(len(issues), size + 1)
        self.assertEqual([previews[item].destination for item in issues[:-1]],
                         [f"api.md#error-{i}-response" for i in range(size)])
        self.assertNotIn(issues[-1], previews)
        self.assertLess(find.call_count, 10 * size)

        # A second scan must see new headings, including close duplicate ties.
        api.write_text("## Error 1 response\n## Error 1 response")
        page.write_text("[Read](api.md#error-1-respons)")
        previews = {}
        _, (issue,), _ = scan_report(self.root, False, previews)
        self.assertNotIn(issue, previews)

    def test_numbered_preview_keeps_sequence_and_leading_zeroes(self):
        counts = {"v1-error-02-response": 1, "v02-error-1-response": 1, "v1-error-2-response": 1}
        self.assertEqual(suggested_id("v1-error-02-respons", counts), "v1-error-02-response")
        self.assertIsNone(suggested_id("v1-error-002-respons", counts))
        self.assertIsNone(suggested_id("error-1-respons", {"error-response": 1, "error-1-response": 1}))

    def test_repeated_fragment_uses_one_match_and_no_new_file_reads(self):
        page = self.root / "guide.md"
        page.write_text("## Café guide\n\n[one](#caf-guide)\n[two](#caf-guide)", encoding="utf-8")
        previews = {}
        with patch("dashboard.suggested_id", wraps=suggested_id) as match, patch(
                "check_links.anchor_counts", wraps=anchor_counts) as counts:
            _, issues, _ = scan_report(self.root, False, previews)
        self.assertEqual(match.call_count, 1)
        self.assertEqual(counts.call_count, 1)
        self.assertEqual(len(issues), 2)
        self.assertEqual([previews[item].destination for item in issues],
                         ["#caf%C3%A9-guide"] * 2)
        self.assertEqual([previews[item].heading for item in issues], ["Café guide"] * 2)
        self.assertEqual([previews[item].line for item in issues], [1] * 2)

    def test_invalid_fragment_gets_encoding_help_without_spelling_preview(self):
        (self.root / "guide.md").write_text("# Café\n\n[bad](#caf%E9)", encoding="utf-8")
        self.run_report(1, ".", "--preview")
        report = self.out.read_text(encoding="utf-8")
        self.assertIn('data-reason="invalid fragment"', report)
        self.assertIn("Use UTF-8 after #", report)
        self.assertNotIn("Suggested destination", report)

    def test_no_repair_for_ambiguous_or_missing_file(self):
        (self.root / "index.md").write_text(
            '## Config\n\n<a id="config"></a>\n\n[x](#config) [y](gone.md#instal)')
        previews = {}
        _, issues, _ = scan_report(self.root, True, previews)
        self.assertEqual([item.reason for item in issues], ["ambiguous anchor", "missing"])
        self.assertEqual(previews, {})
        self.assertNotIn('id="repairable"', render(1, issues, previews=previews))

    def test_map_includes_unlinked_pages_and_missing_destinations(self):
        (self.root / "orphan.md").touch()
        (self.root / "doc.md").write_text(
            "# Home\n[me](#home) [outside](../out.md) [remote](https://example.org/doc.md)\n"
            "[one](lost%20file.md#x) [two](lost%20file.md#y) [image](image.svg)")
        count, issues, network = scan_report(self.root, True)
        self.assertEqual(count, 2)
        self.assertEqual(len(issues), 4)
        self.assertEqual(network["pages"], ["doc.md", "orphan.md"])
        self.assertEqual(network["links"], [("doc.md", "lost file.md", 3)] * 2)
        self.assertIsNone(scan_report(self.root, False)[2])

    def test_map_skips_markdown_named_directories_but_keeps_their_pages(self):
        folder = self.root / "archive.md"
        folder.mkdir()
        (folder / "page.md").touch()
        (self.root / "index.md").write_text(
            "[folder](archive.md/) [also a folder](archive.md)\n"
            "[page](archive.md/page.md) [lost](absent.md)")
        count, issues, network = scan_report(self.root, True)
        self.assertEqual(count, 2)
        self.assertEqual([item.target for item in issues], ["absent.md"])
        self.assertEqual(network["links"], [
            ("index.md", "archive.md/page.md", 2), ("index.md", "absent.md", 2)])

    def test_map_classifies_each_destination_once_and_preserves_lines(self):
        dest = self.root.resolve() / "target.md"
        dest.write_text("# Setup")
        (self.root / "home.md").write_text("[go](target.md#setup)\n" * 50)
        checks = []
        is_dir = Path.is_dir

        def observe(path, **kwargs):
            if path == dest:
                checks.append(path)
            return is_dir(path, **kwargs)

        with patch.object(Path, "is_dir", observe):
            _, issues, network = scan_report(self.root, True)
        self.assertEqual(issues, [])
        self.assertEqual(checks, [dest])
        self.assertEqual(network["links"], [("home.md", "target.md", i) for i in range(1, 51)])

    def test_map_is_opt_in_on_clean_project(self):
        (self.root / "private-name.md").touch()
        self.run_report(0, ".")
        self.assertNotIn("private-name.md", self.out.read_text(encoding="utf-8"))
        self.assertNotIn("Pages with no incoming links", self.out.read_text(encoding="utf-8"))
        self.out.unlink()
        self.run_report(0, ".", "--map", archive=True)
        self.assertIn("private-name.md", self.out.read_text(encoding="utf-8"))

    def test_page_names_remain_inert(self):
        name = "</script><img src=x> $mode 🐍.md"
        network = {"pages": [name], "links": []}
        page = render(1, [], network=network)
        self.assertNotIn("<img", page)
        payload = page.split('id="network">')[1].split("</script>")[0]
        self.assertEqual(json.loads(payload), network)

    def test_empty_and_clean_differ(self):
        self.run_report(1, ".")
        self.assertIn("No Markdown", self.out.read_text(encoding="utf-8"))
        self.out.unlink()
        (self.root / "ok.md").write_text("# Good")
        self.run_report(0, ".")
        self.assertIn("No local link", self.out.read_text(encoding="utf-8"))

    def test_findings_and_no_overwrite(self):
        source = self.root / "index.md"
        source.write_text("[bad](#gone)")
        self.run_report(1, ".")
        original = self.out.read_bytes()
        self.assertIn(b"missing anchor", original)
        self.assertIn(b"line 1", original)
        self.run_report(2, "--demo")
        self.assertEqual(self.out.read_bytes(), original)
        self.out = source
        self.run_report(2, ".")
        self.assertEqual(source.read_text(), "[bad](#gone)")

    def test_unsafe_text_is_inert(self):
        payload = '</script><img src="https://example.org" onerror="alert(1)">'
        page = render(1, [Finding(payload, 1, "missing", payload)])
        self.assertNotIn("<img", page)
        self.assertEqual(page.count("</script>"), 1)
        self.assertIn("&lt;img", page)
        self.assertIn("default-src 'none'", page)

    def test_share_counts_only_uses_known_categories_and_marks_demo_data(self):
        private = "customerXYZ"
        findings = [Finding(private, 1, "missing", private), Finding(private, 2, private, private)]
        for demo, expected in ((False, "Local scan"), (True, "Synthetic demo")):
            page = render(2, findings, demo=demo)
            snippet = page.split('<textarea id="counts"', 1)[1].split('>', 1)[1].split('</textarea>', 1)[0]
            self.assertEqual(snippet.splitlines(), [
                "Codex OSS Starter · " + expected, "Markdown files: 2", "Findings: 2",
                "Affected sources: 1", "Findings by type", "- missing: 1", "- other: 1",
            ])
        self.assertIn("Findings: 0", render(3, []))
