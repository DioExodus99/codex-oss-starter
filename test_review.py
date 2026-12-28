import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from review_docs import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.before = Path(holder.name) / "before"
        self.after = Path(holder.name) / "after"
        self.before.mkdir()
        self.after.mkdir()

    def pages(self, first, second):
        for folder, text in ((self.before, first), (self.after, second)):
            (folder / "README.md").write_text(text, encoding="utf-8")

    def docs(self):
        (self.before / "guide.md").write_text("# Go\nOne\n# Go\nTwo")
        (self.after / "guide.md").write_text("# Go\nTwo\n# Go\nOne")

    def result(self):
        return review(self.before, self.after)

    def test_demo_follows_the_server(self):
        from demo import demonstrate
        self.assertEqual(demonstrate(), ("[Start the server](guide.md#setup)",
                                         "[Start the server](guide.md#server)"))

    def test_demo_does_not_claim_success_if_the_second_swap_is_unverified(self):
        from unittest.mock import patch
        from demo import demonstrate

        def missed_move(before, after, **options):
            result = review(before, after, **options)
            if "#setup-1" in (after / "index.md").read_text(encoding="utf-8"):
                result["possible_retargets"] = []
            return result

        path = self.after / "tour.html"
        with patch("demo.review", side_effect=missed_move), self.assertRaises(RuntimeError):
            demonstrate(path)
        self.assertFalse(path.exists())

    def test_collect_reuses_verified_paths_without_resolving_links_twice(self):
        from unittest.mock import patch
        from check_links import local_path
        from review_docs import collect
        self.docs()
        target = "guide.md?tab=1#%67o"
        (self.before / "index.md").write_text(f"[a]({target})\n[b]({target})")
        with patch("check_links.local_path", wraps=local_path) as resolve, patch(
                "review_docs.local_path", side_effect=AssertionError("duplicate lookup")):
            count, issues, links = collect(self.before.resolve())
        self.assertEqual((count, issues, resolve.call_count), (2, [], 2))
        self.assertEqual(links, {("index.md", "guide.md", "go"): [(1, target), (2, target)]})

    def test_readme_diagram_follows_the_bundled_example(self):
        from xml.etree import ElementTree

        examples = Path(__file__).resolve().parent / "examples"
        before, after = examples / "before", examples / "after"
        report = review(before, after, explain=True)
        self.assertFalse(report["introduced"])
        move, = report["possible_retargets"]
        svg = ElementTree.parse(examples / "section-move.svg").getroot()
        labels = ["".join(node.itertext()) for node in svg.findall(".//{*}text")]
        self.assertIn(move["target"], labels)
        fragment = move["target"].split("#")[1]
        steps = ((before, "before_line", fragment), (after, "landing_line", fragment),
                 (after, "matched_line", move["suggested_anchor"]))
        expected = []
        bodies = []
        for folder, key, anchor in steps:
            line = move["evidence"][key]
            expected.append(f"Line {line} · #{anchor}")
            lines = (folder / move["document"]).read_text(encoding="utf-8").splitlines()
            bodies.append(lines[line + 1])
        self.assertEqual([s for s in labels if s.startswith("Line ")], expected)
        self.assertEqual([s for s in labels if s in bodies], bodies)

    def test_offline_illustration_matches_the_reviewed_example(self):
        from demo import demonstrate
        original, repaired = demonstrate()
        path = Path(__file__).resolve().parent / "examples" / "setup-swap.html"
        html = path.read_text(encoding="utf-8")
        self.assertNotIn("<script", html.lower())
        self.assertIn("default-src 'none'", html)
        panels = html.split("<article ")[1:]
        self.assertEqual(len(panels), 3)
        for panel, link, landing in zip(panels, (original, original, repaired),
                                        ("Start the server.", "Connect the client.",
                                         "Launch the updated server.")):
            self.assertIn(f"<code>{link}</code>", panel)
            self.assertEqual(panel.count('class="section landing"'), 1)
            self.assertIn(f'class="section landing"><b>Setup</b>{landing}</div>', panel)

    def test_existing_error_moves_lines(self):
        self.pages("[x](gone)", "# Note\n\n[x](gone)")
        r = self.result()
        self.assertEqual(r["current_problems"], 1)
        self.assertEqual(r["introduced"], [])

    def test_verified_section_becomes_a_directory(self):
        (self.before / "guide.md").write_text("# Go")
        (self.after / "guide.md").mkdir()
        original = "[read](guide.md#go)"
        changed = ("[folder](guide.md) [folder](guide.md/#go) [folder](guide.md%2F.#go)\n"
                   "[new](guide.md#new) [read](./guide.md?print=1#%67o)\n"
                   "[lost](gone.md) [read](guide.md#go)")
        self.pages(original, changed)
        (self.after / "new.md").write_text(original)
        report = self.result()
        self.assertEqual([(f["line"], f["target"], f["reason"]) for f in report["introduced"]], [
            (2, "./guide.md?print=1#%67o", "expected Markdown file"),
            (3, "gone.md", "missing"),
            (3, "guide.md#go", "expected Markdown file")])
        self.assertEqual(review(self.after, self.after)["introduced"], [])

    def test_bad_fragment_encoding_is_new_even_if_replacement_symbol_exists(self):
        self.pages("[read](guide.md#%EF%BF%BD)", "[read](guide.md#%FF)")
        for folder in (self.before, self.after):
            (folder / "guide.md").write_text('<a id="\ufffd"></a>', encoding="utf-8")
        result = self.result()
        self.assertEqual(result["introduced"], [
            dict(source="README.md", line=1, reason="invalid fragment", target="guide.md#%FF")])
        self.assertEqual(result["possible_retargets"], [])

    def test_extra_copy(self):
        self.pages("[x](gone)", "[x](gone) [y](gone)")
        self.assertEqual(len(self.result()["introduced"]), 1)

    def test_link_added_above_existing_warning_points_to_new_line(self):
        old = "## Archive\n\n[Old notes](lost.md)\n"
        self.pages(old, "[New guide](lost.md)\n\n" + old)
        report = self.result()
        self.assertEqual(report["introduced"], [
            dict(source="README.md", line=1, reason="missing", target="lost.md")])
        self.assertEqual(report["no_longer_reported"], 0)
        self.assertEqual((report["previous_problems"], report["current_problems"]), (1, 2))

    def test_reserve_unchanged_lines_before_matching_edited_duplicates(self):
        old = "[Edit](lost.md)\n[Old](lost.md)\n[Gone](gone.md)"
        self.pages(old, "[Reworded](lost.md)\n[New](lost.md) [Other](a.md)\n[Old](lost.md)")
        report = self.result()
        self.assertEqual([(row["line"], row["target"]) for row in report["introduced"]],
                         [(2, "lost.md"), (2, "a.md")])
        self.assertEqual(report["no_longer_reported"], 1)

    def test_match_repeated_warnings_by_physical_line(self):
        old = "[Old](#missing) [More](#missing)"
        self.pages(old, "New [Guide](#missing)\u2028[Also](#missing)\n" + old)
        self.assertEqual([item["line"] for item in self.result()["introduced"]], [1, 1])

    def test_only_read_source_for_extra_copies_of_existing_problems(self):
        from unittest.mock import patch
        self.pages("[Past](lost.md)", "[Changed](lost.md)\n[New](new.md)\n[More](new.md)")
        with patch("review_docs.finding_lines", side_effect=AssertionError("unexpected reread")):
            self.assertEqual(len(self.result()["introduced"]), 2)

    def test_extra_link_survives_a_failed_line_reread(self):
        from unittest.mock import patch
        self.pages("[Old](lost.md)", "[Old](lost.md)\n[New](lost.md)")
        with patch("review_docs.finding_lines", side_effect=OSError("file changed")):
            self.assertEqual([row["line"] for row in self.result()["introduced"]], [2])

    def test_removed_link(self):
        self.pages("[x](gone)", "fixed")
        self.assertEqual(self.result()["no_longer_reported"], 1)

    def test_skip_moves_through_directory_symlink(self):
        self.docs()
        self.pages("", "[Setup](alias/guide.md#go)")
        try:
            (self.after / "alias").symlink_to(self.after, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        report = self.result()
        self.assertEqual([f["reason"] for f in report["introduced"]], ["symlink path"])
        self.assertEqual(report["possible_retargets"], [])

    def test_unlinked_moves(self):
        self.docs()
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_reordered_code_headings_keep_literal_ids(self):
        link = "[Server](guide.md#__init__)"
        self.pages(link, link)
        server = "## `__init__`\nStart the server.\n"
        client = "## `__init__`\nConnect the client.\n"
        (self.before / "guide.md").write_text(server + client)
        (self.after / "guide.md").write_text(client + server)
        result = review(self.before, self.after, explain=True)
        self.assertEqual(result["current_problems"], 0)
        warning, = result["possible_retargets"]
        self.assertEqual(warning["suggested_anchor"], "__init__-1")
        self.assertEqual(warning["evidence"]["matched_line"], 3)

    def test_hidden_heading_note_does_not_mask_a_section_swap(self):
        link = "[Server](guide.md#setup)"
        self.pages(link, link)
        server = "## Setup<!-- omit in toc -->\nStart server.\n"
        client = "## Setup\nConnect client.\n"
        (self.before / "guide.md").write_text(server + client)
        (self.after / "guide.md").write_text(client + server)
        result = review(self.before, self.after, explain=True)
        self.assertEqual(result["current_problems"], 0)
        warning, = result["possible_retargets"]
        self.assertEqual(warning["suggested_anchor"], "setup-1")
        self.assertEqual(warning["evidence"]["matched_line"], 3)
        self.pages(link, "[Server](guide.md#setup-1)")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_explain_three_distinct_lines(self):
        self.pages("[read](guide.md#go)", "[read](guide.md#go)")
        (self.before / "guide.md").write_text("Intro\nMore\n\n# Go\nOriginal")
        (self.after / "guide.md").write_text("# Go\n\n# Go\nOriginal")
        result = review(self.before, self.after, explain=True)
        warning, = result["possible_retargets"]
        self.assertEqual(warning.pop("evidence"), dict(before_line=4, landing_line=1,
                                                       matched_line=3, match="exact_body"))
        self.assertEqual(result, self.result())

    def test_explain_marker_after_edit(self):
        self.pages("[read](guide.md#go)", "[read](guide.md#go)")
        (self.before / "guide.md").write_text('# Go\n<a id="start"></a>\nPrivate prose')
        (self.after / "guide.md").write_text('Intro\n\n# Go\nOther\n# Go\n<a id="start"></a>\nEdited prose')
        cmd = [sys.executable, str(Path(__file__).with_name("review_docs.py")),
               self.before, self.after, "--explain"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("before line 1, now lands on line 3, same explicit anchor on line 5", result.stdout)
        self.assertIn("review #start", result.stdout)
        self.assertNotIn("prose", result.stdout)

    def test_explain_ambiguous_body_stays_silent(self):
        self.pages("[read](guide.md#go)", "[read](guide.md#go)")
        (self.before / "guide.md").write_text("# Go\nOriginal")
        (self.after / "guide.md").write_text("# Go\nOther\n# Go\nOriginal\n# Go\nOriginal")
        self.assertEqual(review(self.before, self.after, explain=True)["possible_retargets"], [])

    def test_unchanged_document_skips_comparison_only(self):
        from unittest.mock import patch
        self.pages("[read](guide.md#go)", "[read](guide.md#go)\n[missing](guide.md#absent)")
        for root in (self.before, self.after):
            (root / "guide.md").write_text("# Go\nStep one")
        with patch("review_docs.index", side_effect=AssertionError("redundant index")):
            data = self.result()
        self.assertEqual(data["introduced"][0]["reason"], "missing anchor")
        self.assertEqual(data["possible_retargets"], [])

    def test_normalized_newlines(self):
        from unittest.mock import patch
        self.pages("[go](guide.md#go)", "[go](guide.md#go)")
        (self.before / "guide.md").write_bytes(b"# Go\r\nStep one\r\n")
        (self.after / "guide.md").write_bytes(b"# Go\nStep one\n")
        with patch("review_docs.index", side_effect=AssertionError("redundant index")):
            self.assertEqual(self.result()["possible_retargets"], [])

    def test_unreadable_destination_preserves_other_findings(self):
        self.docs()
        links = "[go](guide.md#go)\n[bad](broken.md#read)"
        self.pages(links, links + "\n[also](missing.md)")
        (self.before / "broken.md").write_text("# Read\nOriginal")
        (self.after / "broken.md").write_bytes(b"# Read\n\xff")
        report = self.result()
        self.assertEqual({i["reason"] for i in report["introduced"]}, {"invalid UTF-8", "missing"})
        self.assertEqual(len(report["possible_retargets"]), 1)
        self.assertEqual(report["possible_retargets"][0]["document"], "guide.md")

    def test_repaired_encoding_is_cleared(self):
        self.pages("[go](guide.md#go)", "[go](guide.md#go)")
        (self.before / "guide.md").write_bytes(b"# Go\n\xff")
        (self.after / "guide.md").write_text("# Go\nReadable")
        result = self.result()
        self.assertEqual(result["no_longer_reported"], 1)
        self.assertEqual(result["current_problems"], 0)
        self.assertEqual(result["possible_retargets"], [])

    def test_inline_separators_do_not_create_phantom_headings(self):
        link = "[Server](guide.md#setup)"
        self.pages(link, link)
        for char in ("\u2028", "\u2029", "\x85", "\f", "\v"):
            with self.subTest(char=char):
                intro = f"Note{char}# Setup\n"
                server = "# Setup\nRun the server.\n"
                client = "# Setup\nConnect the client.\n"
                (self.before / "guide.md").write_text(intro + server + client, encoding="utf-8")
                (self.after / "guide.md").write_text(intro + client + server, encoding="utf-8")
                result = review(self.before, self.after, explain=True)
                warning, = result["possible_retargets"]
                self.assertEqual(warning["suggested_anchor"], "setup-1")
                self.assertEqual(warning["evidence"], dict(match="exact_body", before_line=2,
                                                           landing_line=2, matched_line=4))

    def test_unchanged_invalid_destination_remains_counted(self):
        self.pages("[go](guide.md#go)", "[go](guide.md#go)")
        for root in (self.before, self.after):
            (root / "guide.md").write_bytes(b"# Go\n\xff")
        report = self.result()
        self.assertEqual(report["previous_problems"], 1)
        self.assertEqual(report["current_problems"], 1)
        self.assertEqual(report["introduced"], [])

    def test_linked_move(self):
        self.docs()
        self.pages("[read](guide.md#go)", "Intro\n[read](./guide.md#go)")
        result = self.result()
        self.assertEqual(result["current_problems"], 0)
        self.assertEqual(result["possible_retargets"], [
            dict(source="README.md", line=2, target="./guide.md#go",
                 document="guide.md", suggested_anchor="go-1")])

    def test_new_or_corrected_link(self):
        self.docs()
        self.pages("[go](guide.md#go)", "[go](guide.md#go-1)")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_anchor_removed(self):
        self.docs()
        self.pages("[read](guide.md#go)", "[read](guide.md#go)")
        (self.after / "guide.md").write_text("# Renamed\nOne")
        result = self.result()
        self.assertEqual(result["introduced"][0]["reason"], "missing anchor")
        self.assertEqual(result["possible_retargets"], [])

    def test_skip_outside(self):
        self.pages("", "[x](../not-here.md#hidden) [y](https://example.com/a.md#tag)")
        r = self.result()
        self.assertEqual([item["reason"] for item in r["introduced"]], ["outside root"])

    def test_local_fragments(self):
        self.pages("[x](#go)\n# Go\na\n# Go\nb", "[x](#go)\n# Go\nb\n# Go\na")
        self.assertEqual(len(self.result()["possible_retargets"]), 1)

    def test_cli_empty_then_new_issue(self):
        cmd = [sys.executable, str(Path(__file__).with_name("review_docs.py")),
               str(self.before), str(self.after), "--format", "json"]
        def run():
            return subprocess.run(cmd, text=True, capture_output=True, timeout=10)
        self.assertEqual(run().returncode, 2)
        self.pages("", "[x](missing.md)")
        pending = run()
        self.assertEqual(pending.returncode, 1)
        self.assertEqual(json.loads(pending.stdout)["introduced"][0]["line"], 1)
        self.pages("[x](missing.md)", "[x](missing.md)")
        self.assertEqual(run().returncode, 0)

    def test_suggest_stable_name(self):
        self.pages('[g](guide.md#go) [ok](guide.md#server)', '[g](guide.md#go) [ok](guide.md#server)')
        (self.before / "guide.md").write_text('# Go\n<a name="server"></a>\nOld')
        (self.after / "guide.md").write_text('# Go\nOther\n# Go\n<a name="server"></a>\nNew')
        self.assertEqual([m["suggested_anchor"] for m in self.result()["possible_retargets"]], ["server"])


    def test_pair_of_repairs(self):
        self.docs()
        self.pages("[A](guide.md#go)\n[B](guide.md#go-1)",
                   "[A](guide.md#go-1)\n[B](guide.md#go)")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_mix_of_fixed_and_stale_links(self):
        self.docs()
        self.pages("[A](guide.md#go)\n[B](guide.md#go-1)",
                   "[A](guide.md#go-1)\n[B](guide.md#go-1)")
        self.assertEqual([w["line"] for w in self.result()["possible_retargets"]], [2])

    def test_repaired_and_reordered(self):
        self.docs()
        self.pages("[A](guide.md#go)\n[B](guide.md#go-1)",
                   "Header\n[B](guide.md#go)\n[A](guide.md#go-1)")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_reference_repairs(self):
        self.docs()
        labels = "[A][one]\n[B][two]\n\n"
        self.pages(labels + "[one]: guide.md#go\n[two]: guide.md#go-1",
                   labels + "[one]: guide.md#go-1\n[two]: guide.md#go")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_repeated_labels_under_distinct_headings(self):
        self.docs()
        self.pages("## Server\n[Read](guide.md#go)\n## Client\n[Read](guide.md#go-1)",
                   "## Client\n[Read](guide.md#go)\n## Server\n[Read](guide.md#go-1)")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_headings_only_suppress_repaired_link(self):
        self.docs()
        self.pages("## Server\n[Read](guide.md#go)\n## Client\n[Read](guide.md#go-1)",
                   "## Server\n[Read](guide.md#go-1)\n## Client\n[Read](guide.md#go-1)")
        warning, = self.result()["possible_retargets"]
        self.assertEqual((warning["line"], warning["suggested_anchor"]), (4, "go"))

    def test_removing_a_menu_does_not_reopen_a_repaired_link(self):
        self.docs()
        original = "## Server\n[Read](guide.md#go)\n## Client\n[Read](guide.md#go-1)"
        self.pages(original, "## Server\n[Read](guide.md#go-1)")
        self.assertEqual(self.result()["possible_retargets"], [])
        self.pages(original, "## Server\n[Read](guide.md#go)")
        warning, = self.result()["possible_retargets"]
        self.assertEqual((warning["line"], warning["suggested_anchor"]), (2, "go-1"))

    def test_single_survivor_still_needs_a_unique_unchanged_heading(self):
        self.docs()
        for old, new in (("Server", "Renamed"), ("Client!", "Client!"), ("Server", "Server\n## Server")):
            with self.subTest(old=old, new=new):
                self.pages(f"## {old}\n[Read](guide.md#go)\n## Client\n[Read](guide.md#go-1)",
                           f"## {new}\n[Read](guide.md#go-1)")
                warning, = self.result()["possible_retargets"]
                self.assertEqual(warning["suggested_anchor"], "go")

    def test_adding_a_menu_preserves_repair_and_stale_link_position(self):
        self.docs()
        row = "[Start](guide.md#go{}) | [Stop](guide.md#go{})"
        self.pages("## Server\n" + row.format("", "-1"),
                   "## Client\n" + row.format("-1", "") + "\n## Server\n" + row.format("-1", "-1"))
        warnings = self.result()["possible_retargets"]
        self.assertEqual(sorted((w["line"], w.get("link_position"), w["suggested_anchor"])
                                for w in warnings),
                         [(2, None, "go"), (2, None, "go-1"), (4, 2, "go")])

    def test_underlined_source_headings(self):
        self.docs()
        self.pages("Server\n---\n[Read](guide.md#go)\n\nClient\n---\n[Read](guide.md#go-1)",
                   "Server\n---\n[Read](guide.md#go-1)\n\nClient\n---\n[Read](guide.md#go)")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_source_slug_collision_keeps_alert(self):
        self.docs()
        self.pages("## Run!\n[Read](guide.md#go)\n## Run?\n[Read](guide.md#go-1)",
                   "## Run!\n[Read](guide.md#go-1)\n## Run?\n[Read](guide.md#go)")
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_repeats_under_same_heading_keep_alert(self):
        self.docs()
        self.pages("## Help\n[Read](guide.md#go)\n[Read](guide.md#go-1)",
                   "## Help\n[Read](guide.md#go-1)\n[Read](guide.md#go)")
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_changed_source_titles_keep_alert(self):
        self.docs()
        self.pages("## Server\n[Read](guide.md#go)\n## Client\n[Read](guide.md#go-1)",
                   "## SERVER\n[Read](guide.md#go-1)\n## CLIENT\n[Read](guide.md#go)")
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_fenced_headings_cannot_create_context(self):
        self.docs()
        self.pages("~~~\n## A\n~~~\n[Read](guide.md#go)\n~~~\n## B\n~~~\n[Read](guide.md#go-1)",
                   "~~~\n## A\n~~~\n[Read](guide.md#go-1)\n~~~\n## B\n~~~\n[Read](guide.md#go)")
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_repeated_labels_keep_warning(self):
        self.docs()
        self.pages("[Read](guide.md#go)\n[Read](guide.md#go-1)",
                   "[Read](guide.md#go-1)\n[Read](guide.md#go)")
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_repaired_inline_row_follows_both_moves(self):
        self.docs()
        self.pages("[A](guide.md#go) [B](guide.md#go-1)",
                   "[A](guide.md#go-1) [B](guide.md#go)")
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_reference_menus_follow_definitions_in_reading_order(self):
        self.docs()
        for row in ("[Server][ srv ] | [Client][cli]", "[Srv][] | [Cli][]", "[Srv] | [Cli]",
                    "[Server][srv] | [Client][cli] | [Daemon][srv]"):
            with self.subTest(row=row):
                page = (row + "\n\n~~~\n[cli]: ignored.md\n~~~\n\n"
                        "[CLI]: guide.md#{}\n[srv]: guide.md#{}\n[cli]: ignored.md\n")
                old = page.format("go-1", "go")
                self.pages(old, page.format("go", "go-1"))
                self.assertEqual(self.result()["possible_retargets"], [])
                self.pages(old, "Intro\n" + page.format("go-1", "go-1"))
                warning, = self.result()["possible_retargets"]
                self.assertEqual((warning["line"], warning["link_position"], warning["target"],
                                  warning["suggested_anchor"]), (2, 2, "guide.md#go-1", "go"))

    def test_quote_and_note_markers_are_not_menu_links(self):
        self.docs()
        row = "[One](guide.md#{}) | [Two][b]\n\n[b]: guide.md#{}"
        for prefix in ("> ", "> > ", "> [!NOTE]\n> ", "See [^nav].\n\n[^nav]: "):
            with self.subTest(prefix=prefix):
                old = prefix + row.format("go", "go-1")
                self.pages(old, prefix + row.format("go-1", "go"))
                self.assertEqual(self.result()["possible_retargets"], [])
                self.pages(old, prefix + row.format("go-1", "go-1"))
                warning, = self.result()["possible_retargets"]
                self.assertEqual((warning["line"], warning["link_position"], warning["suggested_anchor"]),
                                 (1 + prefix.count("\n"), 2, "go"))

    def test_task_menus_count_only_links_and_keep_checkbox_state(self):
        self.docs()
        row = "[One](guide.md#{}) | [Two](guide.md#{})\n\n[x]: unused.md"
        for prefix in ("- [x] ", "> - [ ] ", "1. [X] "):
            with self.subTest(prefix=prefix):
                self.pages(prefix + row.format("go", "go-1"), prefix + row.format("go-1", "go-1"))
                report = self.result()
                self.assertEqual(report["current_problems"], 0)
                warning, = report["possible_retargets"]
                self.assertEqual((warning["link_position"], warning["suggested_anchor"]), (2, "go"))
        self.pages("- [ ] " + row.format("go", "go-1"), "- [x] " + row.format("go-1", "go"))
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_changing_quote_depth_or_note_name_keeps_warnings(self):
        self.docs()
        row = "[One](guide.md#{}) | [Two](guide.md#{})"
        for first, second in (("", "> "), ("> ", ">> "),
                              ("See [^a].\n\n[^a]: ", "See [^b].\n\n[^b]: ")):
            with self.subTest(first=first, second=second):
                self.pages(first + row.format("go", "go-1"), second + row.format("go-1", "go"))
                warnings = self.result()["possible_retargets"]
                self.assertEqual(len(warnings), 2)
                self.assertTrue(all("link_position" not in w for w in warnings))

    def test_reference_menus_require_stable_labels_and_verified_neighbors(self):
        self.docs()
        row = "[Server][srv] | [Client][cli]"
        definitions = "\n\n[srv]: guide.md#{}\n[cli]: guide.md#{}\n[web]: https://example.org/"
        for first, second in ((row, row.replace("[srv]", "[SRV]")),
                              (row + " [web]", row + " [web]"),
                              (row + " [missing]", row + " [missing]"),
                              ("[Read][srv] [read][cli]", "[Read][srv] [read][cli]")):
            with self.subTest(first=first, second=second):
                self.pages(first + definitions.format("go", "go-1"),
                           second + definitions.format("go-1", "go"))
                warnings = self.result()["possible_retargets"]
                self.assertEqual(len(warnings), 2)
                self.assertTrue(all("link_position" not in w for w in warnings))

    def test_code_labels_keep_only_the_stale_api_link(self):
        self.docs()
        for row in ('[`serve()`](<guide.md#{}> "Run") | [`stop()`](guide.md#{})',
                    '[`serve()`][s] | [Stop](guide.md#{1})\n\n[s]: guide.md#{0}',
                    '[`serve()`][] | [`stop()`]\n\n[`serve()`]: guide.md#{}\n[`stop()`]: guide.md#{}'):
            with self.subTest(row=row):
                before = row.format("go", "go-1")
                self.pages(before, row.format("go-1", "go"))
                self.assertEqual(self.result()["possible_retargets"], [])
                self.pages(before, row.format("go-1", "go-1"))
                warning, = self.result()["possible_retargets"]
                self.assertEqual((warning["line"], warning["link_position"], warning["suggested_anchor"]),
                                 (1, 2, "go"))

    def test_code_reference_keys_keep_their_backticks(self):
        self.docs()
        row = ("[`run()`][] | [`stop()`]\n\n[`run()`]: guide.md#go\n[`stop()`]: guide.md#go-1\n"
               "[run()]: guide.md#{}\n[stop()]: guide.md#{}")
        self.pages(row.format("go", "go-1"), row.format("go-1", "go"))
        warnings = self.result()["possible_retargets"]
        self.assertEqual(sorted((w["link_position"], w["suggested_anchor"]) for w in warnings),
                         [(1, "go-1"), (2, "go")])

    def test_code_labels_need_distinct_names_and_stable_markup(self):
        self.docs()
        row = "[`run()`](guide.md#{}) | [Stop](guide.md#{})"
        for pattern in (row.replace("Stop", "RUN()"), row.replace("Stop", "_run()_"),
                        row.replace("Stop", "` RUN() `"), row.replace("Stop", "` `"),
                        row.replace("Stop", "Do `stop`"), row.replace("Stop", "``stop``"),
                        row + " `extra`", row + " [`extra`](other.md)"):
            with self.subTest(pattern=pattern):
                self.pages(pattern.format("go", "go-1"), pattern.format("go-1", "go"))
                warnings = self.result()["possible_retargets"]
                self.assertEqual(len(warnings), 2)
                self.assertTrue(all("link_position" not in w for w in warnings))
        self.pages(row.format("go", "go-1"), row.format("go-1", "go").replace("`", ""))
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_titled_api_menu_keeps_the_position_of_a_stale_link(self):
        for folder, text in ((self.before, "# Go\nOne\n# Go\nTwo"),
                             (self.after, "# Go\nTwo\n# Go\nOne")):
            (folder / "API guide.md").write_text(text)
        row = """[C++ (SDK)](<API guide.md#{}> 'One') | [C#](<API guide.md#{}> "Two (SDK)")"""
        old = row.format("go", "go-1")
        self.pages(old, row.format("go-1", "go"))
        self.assertEqual(self.result()["possible_retargets"], [])
        self.pages(old, row.format("go-1", "go-1"))
        warning, = self.result()["possible_retargets"]
        self.assertEqual((warning["link_position"], warning["target"], warning["suggested_anchor"]),
                         (2, "API guide.md#go-1", "go"))

    def test_api_menus_require_unchanged_titles_and_distinct_labels(self):
        self.docs()
        row = "[build()](guide.md#{} 'Build') | [test()](guide.md#{} 'Test')"
        old, fixed = row.format("go", "go-1"), row.format("go-1", "go")
        self.pages(old, fixed)
        self.assertEqual(self.result()["possible_retargets"], [])
        for first, second in ((old, fixed.replace("Build", "New")),
                              (old.replace("test()", "Build()"), fixed.replace("test()", "Build()")),
                              ("<b>" + old + "</b>", "<b>" + fixed + "</b>"),
                              ("!" + old, "!" + fixed)):
            with self.subTest(first=first, second=second):
                self.pages(first, second)
                warnings = self.result()["possible_retargets"]
                self.assertEqual(len(warnings), 2)
                self.assertTrue(all("link_position" not in w for w in warnings))

    def test_navigation_row_past_an_unchanged_link_to_another_guide(self):
        self.docs()
        for folder in (self.before, self.after):
            (folder / "intro.md").write_text("# Go\nWelcome")
        row = "[Home](intro.md#go) | [One](guide.md#{}) | [Two](guide.md#{})"
        original = row.format("go", "go-1")
        self.pages(original, row.format("go-1", "go"))
        self.assertEqual(self.result()["possible_retargets"], [])
        self.pages(original, "Intro\n" + row.format("go-1", "go-1"))
        stale, = self.result()["possible_retargets"]
        self.assertEqual((stale["line"], stale["link_position"], stale["document"],
                          stale["suggested_anchor"]), (2, 3, "guide.md", "go"))

    def test_menu_tracks_independent_moves_and_rejects_changed_documents(self):
        self.docs()
        (self.before / "api.md").write_text("# Go\nA\n# Go\nB\n# Go\nC")
        (self.after / "api.md").write_text("# Go\nC\n# Go\nA\n# Go\nB")
        old = "[One](guide.md#go) [A](api.md#go) [Two](guide.md#go-1) [B](api.md#go-1)"
        new = "[One](guide.md#go-1) [A](api.md#go-1) [Two](guide.md#go) [B](api.md#go-1)"
        self.pages(old, new)
        stale, = self.result()["possible_retargets"]
        self.assertEqual((stale["link_position"], stale["document"], stale["suggested_anchor"]),
                         (4, "api.md", "go-2"))
        self.pages(old, new.replace("[One](guide", "[One](api").replace("[A](api", "[A](guide"))
        warnings = self.result()["possible_retargets"]
        self.assertEqual(len(warnings), 4)
        self.assertTrue(all("link_position" not in item for item in warnings))

    def test_mixed_menu_still_needs_each_destination_to_resolve(self):
        self.docs()
        for folder in (self.before, self.after):
            (folder / "intro.md").write_text("# Welcome")
        for home in ("intro.md", "intro.md#absent", "https://example.org/"):
            with self.subTest(home=home):
                row = "[Home](" + home + ") [One](guide.md#{}) [Two](guide.md#{})"
                self.pages(row.format("go", "go-1"), row.format("go-1", "go"))
                warnings = self.result()["possible_retargets"]
                self.assertEqual(len(warnings), 2)
                self.assertTrue(all("link_position" not in item for item in warnings))

    def test_repeated_mixed_rows_keep_heading_context(self):
        self.docs()
        for folder in (self.before, self.after):
            (folder / "intro.md").write_text("# Home")
        row = "[Home](intro.md#home) [Read](guide.md#{})"
        one, two = row.format("go"), row.format("go-1")
        self.pages(f"## A\n{one}\n## B\n{two}", f"## B\n{two}\n## A\n{two}")
        stale, = self.result()["possible_retargets"]
        self.assertEqual((stale["line"], stale["link_position"], stale["suggested_anchor"]),
                         (2, 2, "go"))

    def test_repeated_navigation_rows_follow_reordered_source_headings(self):
        def row(start, stop):
            return f"[Start](guide.md#{start}) | [Stop](guide.md#{stop})"

        (self.before / "guide.md").write_text("# Go\nA\n# Go\nB\n# Go\nC\n# Go\nD")
        (self.after / "guide.md").write_text("# Go\nC\n# Go\nD\n# Go\nA\n# Go\nB")
        first = row("go", "go-1")
        second = row("go-2", "go-3")
        original = f"## Server\n{first}\n## Client\n{second}"
        self.pages(original, f"## Client\n{first}\n## Server\n{second}")
        self.assertEqual(self.result()["possible_retargets"], [])
        stale = row("go-2", "go-1")
        self.pages(original, f"## Client\n{first}\n## Server\n{stale}")
        warning, = self.result()["possible_retargets"]
        self.assertEqual((warning["line"], warning["link_position"], warning["suggested_anchor"]),
                         (4, 2, "go-3"))

    def test_repeated_submenus_follow_parents_and_keep_stale_position(self):
        (self.before / "guide.md").write_text("# Go\nA\n# Go\nB\n# Go\nC\n# Go\nD")
        (self.after / "guide.md").write_text("# Go\nC\n# Go\nD\n# Go\nA\n# Go\nB")
        first = "[Start](guide.md#go) | [Stop](guide.md#go-1)"
        second = "[Start](guide.md#go-2) | [Stop](guide.md#go-3)"
        original = f"## Server\n### Actions\n{first}\n## Client\n### Actions\n{second}"
        self.pages(original, f"## Client\n### Actions\n{first}\n## Server\n### Actions\n{second}")
        self.assertEqual(self.result()["possible_retargets"], [])
        stale = second.replace("go-3", "go-1")
        self.pages(original, f"## Server\n### Actions\n{stale}")
        item, = self.result()["possible_retargets"]
        self.assertEqual((item["line"], item["link_position"], item["suggested_anchor"]),
                         (3, 2, "go-3"))

    def test_repeated_submenus_follow_unique_ancestor_paths(self):
        self.docs()
        row = "[Read](guide.md#go{})"
        for pattern in ("{}\n=====\nActions\n---\n", "## {}\n#### API\n##### Actions\n"):
            with self.subTest(pattern=pattern):
                left, right = (pattern.format(name) for name in ("Server", "Client"))
                self.pages(left + row.format("") + "\n\n" + right + row.format("-1"),
                           left + row.format("-1") + "\n\n" + right + row.format(""))
                self.assertEqual(self.result()["possible_retargets"], [])

    def test_ambiguous_ancestors_and_siblings_keep_warnings(self):
        self.docs()
        for left, right in (("## A", "## A!"), ("## A\n### API", "## A!\n### API"),
                            ("## A", ""), ("### A", "### B"), ("# !!!\n## A", "## B"),
                            ("~~~\n## A\n~~~", "~~~\n## B\n~~~")):
            with self.subTest(left=left, right=right):
                row = "\n### Actions\n[Read](guide.md#go{})"
                self.pages(left + row.format("") + "\n" + right + row.format("-1"),
                           left + row.format("-1") + "\n" + right + row.format(""))
                self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_nested_row_needs_unchanged_titles_and_unique_ancestors(self):
        self.docs()
        server = "## Server\n### Actions\n[Read](guide.md#go)"
        client = "## Client\n### Actions\n[Read](guide.md#go-1)"
        original = server + "\n" + client
        repaired = server.replace("#go", "#go-1")
        for current in (repaired.replace("Server", "New"), repaired.replace("Actions", "ACTIONS"),
                        "## Server!\n" + repaired):
            with self.subTest(current=current):
                self.pages(original, current)
                item, = self.result()["possible_retargets"]
                self.assertEqual(item["suggested_anchor"], "go")

    def test_unique_nearest_heading_survives_an_unrelated_parent_rename(self):
        self.docs()
        first = "## A\n### Server\n[Read](guide.md#go)\n### Client\n[Read](guide.md#go-1)"
        second = "## B\n### Server\n[Read](guide.md#go-1)\n### Client\n[Read](guide.md#go)"
        self.pages(first, second)
        self.assertEqual(self.result()["possible_retargets"], [])

    def test_ambiguous_or_renamed_heading_cannot_clear_repeated_rows(self):
        self.docs()
        for old, new in (("## Help\n{}\n{}", "## Help\n{}\n{}"),
                         ("## A\n{}\n## A!\n{}", "## A\n{}\n## A!\n{}"),
                         ("## A\n{}\n## B\n{}", "## X\n{}\n## Y\n{}")):
            with self.subTest(old=old, new=new):
                first = "[Start](guide.md#go) | [Stop](guide.md#go-1)"
                second = "[Start](guide.md#go-1) | [Stop](guide.md#go)"
                self.pages(old.format(first, second), new.format(second, first))
                warnings = self.result()["possible_retargets"]
                self.assertEqual(len(warnings), 4)
                self.assertTrue(all("link_position" not in w for w in warnings))

    def test_table_only_suppresses_the_repaired_occurrence(self):
        self.docs()
        before = "| [Server](guide.md#go) | [Client](guide.md#go-1) |"
        for fixed in ("guide.md#go-1", "./guide.md#%67o-1"):
            with self.subTest(fixed=fixed):
                self.pages(before, "Intro\n| [Server](" + fixed + ") | [Client](guide.md#go-1) |")
                warning, = self.result()["possible_retargets"]
                self.assertEqual(warning["link_position"], 2)
                self.assertEqual((warning["line"], warning["target"], warning["suggested_anchor"]),
                                 (2, "guide.md#go-1", "go"))

    def test_ambiguous_or_changed_inline_rows_keep_warnings(self):
        self.docs()
        row = "[A]({0}) [B]({1})"
        first, second = "guide.md#go", "guide.md#go-1"
        for pattern in ("[Read]({0}) [read]({1})", "[Read]({0}) [Read]({1})",
                        row + " [other](other.md)", row + "\n" + row, row + " `x`"):
            with self.subTest(pattern=pattern):
                self.pages(pattern.format(first, second), pattern.format(second, first))
                warnings = self.result()["possible_retargets"]
                self.assertEqual(len(warnings), pattern.count("{"))
                self.assertTrue(all("link_position" not in w for w in warnings))
        self.pages(row.format(first, second), "New context " + row.format(second, first))
        self.assertEqual(len(self.result()["possible_retargets"]), 2)

    def test_three_links_one_stale_after_rotation(self):
        (self.before / "guide.md").write_text("# Go\nA\n# Go\nB\n# Go\nC")
        (self.after / "guide.md").write_text("# Go\nB\n# Go\nC\n# Go\nA")
        self.pages("[A](guide.md#go) [B](guide.md#go-1) [C](guide.md#go-2)",
                   "[A](guide.md#go-2) [B](guide.md#go) [C](guide.md#go-2)")
        warning, = self.result()["possible_retargets"]
        self.assertEqual(warning["link_position"], 3)
        self.assertEqual((warning["target"], warning["suggested_anchor"]),
                         ("guide.md#go-2", "go-1"))

    def test_html_link_repairs(self):
        self.docs()
        a = '<a href="guide.md#go">A</a>\n<a href="guide.md#go-1">B</a>'
        b = '<a href="guide.md#go-1">A</a>\n<a href="guide.md#go">B</a>'
        self.pages(a, b)
        self.assertEqual(self.result()["possible_retargets"], [])


if __name__ == "__main__":
    unittest.main()
