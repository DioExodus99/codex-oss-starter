"""End-to-end tests use temporary projects and the active Python interpreter."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.script = Path(__file__).resolve().with_name("check_links.py")

    def invoke(self, *args):
        return subprocess.run([sys.executable, str(self.script), *args], cwd=self.root,
                              capture_output=True, text=True, timeout=10)

    def report(self, status, *args):
        run = self.invoke("--format", "json", *args)
        self.assertEqual(run.returncode, status, run.stderr)
        self.assertEqual(run.stderr, "")
        result = json.loads(run.stdout)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["problems"], len(result["findings"]))
        return result

    def test_backlinks_before_and_after_rename(self):
        page = self.root / "README.md"
        links = "[![badge](https://example.org/b.svg)](#install)\n[Install](#install)\n"
        page.write_text(links + "## Install")
        (self.root / "SECURITY.md").write_text("[setup](/README.md#%69nstall)")
        args = ("--backlinks", "README.md#install")
        result = self.invoke(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "README.md:1: #install", "README.md:2: #install",
            "SECURITY.md:1: /README.md#%69nstall", "Backlinks: 3.",
            "Markdown files: 2. Problems: 0."])
        page.write_text(links.replace("#install", "#quick-install") + "## Quick Install")
        self.assertEqual(self.report(0, *args)["problems"], 0)
        report = self.report(1, *args, "--anchors")
        self.assertEqual(report["backlinks"], [
            dict(source="SECURITY.md", line=1, target="/README.md#%69nstall")])
        self.assertEqual(report["findings"][0]["reason"], "missing anchor")

    def test_directory_urls_resolve_html_padding_and_keep_original_backlinks(self):
        (self.root / "photo.png").touch()
        (self.root / "page.md").write_text('<img src=" photo.png ">')
        args = ("--directory-urls", "--backlinks", "photo.png")
        result = self.report(1, *args)
        self.assertEqual(result["backlinks"], [dict(source="page.md", line=1, target=" photo.png ")])
        self.assertEqual(result["findings"], [
            dict(source="page.md", line=1, reason="missing at directory URL",
                 target=" photo.png ", site_path="page/photo.png")])
        (self.root / "page").mkdir()
        (self.root / "page" / "photo.png").touch()
        self.assertEqual(self.report(0, *args)["findings"], [])

    def test_directory_urls_warn_only_for_images_lost_after_the_move(self):
        images = self.root / "images"
        images.mkdir()
        (images / "a b.png").touch()
        target = "images/a%20b.png?v=2#icon"
        text = f'![A]({target})\n\nSee <img src="{target}"> and <a href="{target}">original</a>.'
        for name in ("README.md", "index.md", "guide.md"):
            (self.root / name).write_text(text)
        self.assertEqual(self.report(0, "--anchors")["findings"], [])
        flags = ("--directory-urls", "--anchors", "--backlinks", "images/a%20b.png")
        result = self.report(1, *flags)
        self.assertEqual(len(result["backlinks"]), 9)
        self.assertEqual(result["findings"], [
            dict(source="guide.md", line=3, target=target, reason="missing at directory URL",
                 site_path="guide/images/a b.png")])
        self.assertIn("guide/images/a b.png", self.invoke(*flags).stderr)
        self.assertFalse((self.root / "guide").exists())
        (self.root / "guide" / "images").mkdir(parents=True)
        (self.root / "guide" / "images" / "a b.png").touch()
        self.assertEqual(self.report(0, *flags)["findings"], [])

    def test_directory_urls_keep_source_errors_and_handle_nested_pages(self):
        (self.root / "docs").mkdir()
        (self.root / "img.png").touch()
        (self.root / "docs" / "intro.md").write_text(
            '<picture>\n<source srcset="../img.png 1x, /img.png 2x, https://example.org/a 3x">\n'
            '<img src="lost.png">\n</picture>')
        result = self.report(1, "--directory-urls")
        self.assertEqual(result["findings"], [
            dict(source="docs/intro.md", line=2, reason="missing at directory URL",
                 target="../img.png", site_path="docs/img.png"),
            dict(source="docs/intro.md", line=3, reason="missing", target="lost.png")])
        self.assertEqual(self.invoke("--directory-urls", "--anchors-only").returncode, 2)

    def test_directory_urls_never_follow_a_simulated_page_symlink(self):
        (self.root / "shot.png").touch()
        (self.root / "guide.md").write_text('<img src="shot.png">')
        try:
            (self.root / "guide").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        item, = self.report(1, "--directory-urls")["findings"]
        self.assertEqual(item["reason"], "symlink path at directory URL")

    def test_footnote_backlink_points_to_the_link_in_the_note(self):
        (self.root / "notes.md").write_text(
            "See [^manual], [^manual] and [^status].\n\n"
            "[^manual]: [Read](guide.md#setup)\n[^status]: verified\n[^draft]: [draft](draft.md)")
        (self.root / "guide.md").write_text("# Start")
        report = self.report(1, "--anchors", "--backlinks", "guide.md")
        item = dict(source="notes.md", line=3, target="guide.md#setup")
        self.assertEqual(report["backlinks"], [item])
        self.assertEqual(report["findings"], [dict(item, reason="missing anchor")])

    def test_backlinks_to_deleted_file_and_invalid_queries(self):
        (self.root / "guide.md").write_text(
            "[a](old%20doc.md) [b](old%20doc.md#intro) [web](https://example.org/old%20doc.md)")
        report = self.report(1, "--backlinks", "old doc.md")
        self.assertEqual(len(report["backlinks"]), 2)
        self.assertEqual(report["problems"], 2)
        self.assertEqual(self.report(1, "--backlinks", "other.md")["backlinks"], [])
        for invalid in ("#intro", "../escape", "https://example.org/doc.md", "doc.md?q=1"):
            self.assertEqual(self.invoke("--backlinks", invalid).returncode, 2)

    def test_directory_mismatch_counts_as_path_warning_and_retains_backlink(self):
        (self.root / "guide.md").write_text("# Start\n[go](guide.md%2F#start)")
        report = self.report(0, "--anchors-only", "--backlinks", "guide.md")
        self.assertEqual(report["omitted_path_warnings"], 1)
        self.assertEqual(report["backlinks"], [dict(source="guide.md", line=2,
                                                   target="guide.md%2F#start")])
        full = self.report(1, "--anchors")
        self.assertEqual(full["findings"][0]["reason"], "not a directory")

    def test_invalid_encoding_in_backlink_queries(self):
        for target in ("bad%ff.md", "a%00.md", "a.md#%ff", "a.md#%00"):
            with self.subTest(target=target):
                self.assertEqual(self.invoke("--backlinks", target).returncode, 2)
        self.assertEqual(self.invoke("--links-into", "bad%ff").returncode, 2)

    def test_invalid_fragments_still_have_file_backlinks(self):
        (self.root / "guide.md").write_text('<a id="\ufffd"></a>', encoding="utf-8")
        (self.root / "index.md").write_text("[bad](guide.md#%FF) [ok](guide.md#%EF%BF%BD)")
        whole = self.report(0, "--backlinks", "guide.md")
        self.assertEqual(len(whole["backlinks"]), 2)
        section = self.report(1, "--anchors-only", "--backlinks", "guide.md#%EF%BF%BD")
        self.assertEqual(section["omitted_path_warnings"], 0)
        self.assertEqual([f["target"] for f in section["backlinks"]], ["guide.md#%EF%BF%BD"])
        self.assertEqual(section["findings"], [
            dict(source="index.md", line=1, reason="invalid fragment", target="guide.md#%FF")])

    def test_multiple_backlinks_union_preserves_occurrences(self):
        (self.root / "guide.md").write_text(
            "## Install\n## Run\n[a](#install) [b](#run) [c](#install)")
        args = ("--backlinks", "guide.md#install", "--backlinks", "guide.md#run")
        matches = self.report(0, *args)["backlinks"]
        self.assertEqual([item["target"] for item in matches], ["#install", "#run", "#install"])
        self.assertEqual(self.report(0, *args, "--backlinks", "./guide.md")["backlinks"], matches)
        self.assertEqual(self.invoke("--backlinks", "../outside", *args).returncode, 2)

    def test_retired_link_can_still_resolve(self):
        page = self.root / "guide.md"
        page.write_text("## Setup\n## Server\n[Server](#setup)")
        args = ("--backlinks", "guide.md#setup", "--anchors", "--fail-on-backlinks")
        report = self.report(1, *args)
        self.assertEqual(report["problems"], 0)
        self.assertTrue(report["backlink_failure"])
        self.assertIn("Matched a watched destination", self.invoke(*args).stderr)
        page.write_text("## Setup\n## Server\n[Server](#server)")
        self.assertFalse(self.report(0, *args)["backlink_failure"])
        self.assertEqual(self.invoke("--fail-on-backlinks").returncode, 2)

    def test_links_into_folder_excludes_internal_navigation_and_similar_names(self):
        folder = self.root / "phase notes"
        (folder / "data").mkdir(parents=True)
        (folder / "data" / "a.txt").touch()
        (folder / "index.md").write_text("## One\n[local](data/a.txt) [same](#one)")
        (self.root / "phase notes-old").mkdir()
        (self.root / "README.md").write_text(
            "[first](phase%20notes/index.md#one) [second](/phase%20notes/data/a.txt)\n"
            "[index](phase%20notes/) [old](phase%20notes-old/) [remote](https://example.org/)")
        args = ("--links-into", "phase notes/", "--anchors")
        matches = self.report(0, *args)["backlinks"]
        self.assertEqual([m["target"] for m in matches],
                         ["phase%20notes/index.md#one", "/phase%20notes/data/a.txt", "phase%20notes/"])
        self.assertEqual(self.report(0, *args, "--backlinks", "phase notes/index.md#other",
                                     "--links-into", "phase notes")["backlinks"], matches)
        self.assertTrue(self.report(1, *args, "--fail-on-backlinks")["backlink_failure"])
        self.assertIn("Backlinks: 3.", self.invoke(*args).stdout)

    def test_links_into_overlapping_folders_uses_nearest_boundary(self):
        folder = self.root / "docs" / "old notes"
        folder.mkdir(parents=True)
        (folder / "a.md").write_text("## One\n[same](#one) [folder](./) [up](../)")
        (self.root / "docs/index.md").write_text("[folder](old%20notes/) [doc](old%20notes/a.md#one)")
        (self.root / "start.md").write_text("[doc](docs/old%20notes/a.md#one)")
        args = ("--anchors", "--links-into", "docs", "--links-into", "docs/old%20notes")
        matches = self.report(0, *args)["backlinks"]
        self.assertEqual([m["target"] for m in matches],
                         ["docs/old%20notes/a.md#one", "old%20notes/", "old%20notes/a.md#one"])
        # An exact query still includes an internal link, without duplicating incoming links.
        combined = self.report(1, *args, "--backlinks", "docs/old notes/a.md#one", "--fail-on-backlinks")
        self.assertEqual(combined["backlinks"], matches + [
            dict(source="docs/old notes/a.md", line=2, target="#one")])

    def test_links_into_missing_and_nested_folders(self):
        (self.root / "docs").mkdir()
        (self.root / "docs/index.md").write_text("[data](data/book.csv) [old](../gone/a.md)")
        report = self.report(1, "--links-into", "docs", "--links-into", "docs/data",
                             "--links-into", "gone", "--backlinks", "gone/a.md")
        self.assertEqual([m["target"] for m in report["backlinks"]], ["data/book.csv", "../gone/a.md"])
        self.assertEqual(report["problems"], 2)
        for value in ("../outside", "docs#id", "docs/index.md", ".", "https://example.org/"):
            self.assertEqual(self.invoke("--links-into", value).returncode, 2)

    def test_compatibility(self):
        (self.root / "doc.md").write_text("[lost](lost.md)")
        run = self.invoke()
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, "Markdown files: 1. Problems: 1.\n")
        self.assertEqual(run.stderr, "doc.md:1: missing: lost.md\n")

    def test_order_and_line_numbers(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "z.MD").write_text("[x](../../elsewhere)")
        (self.root / "a.md").write_text("# Read\n[hello](a%20b)\n")
        a = self.report(1)
        self.assertEqual(a, self.report(1, "."))
        self.assertEqual(a["files"], 2)
        self.assertEqual(a["findings"], [
            dict(source="a.md", line=2, reason="missing", target="a%20b"),
            dict(source="docs/z.MD", line=1, reason="outside root", target="../../elsewhere")])

    def test_empty(self):
        self.assertEqual(self.report(0)["files"], 0)
        self.assertEqual(self.report(1, "--fail-empty")["findings"][0]["reason"],
                         "no Markdown files")

    def test_invalid_directory(self):
        run = self.invoke("--format", "json", "absent")
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")

    def test_bad_encoding(self):
        (self.root / "bad.md").write_bytes(b"\xff")
        self.assertEqual(self.report(1)["findings"],
                         [dict(source="bad.md", line=None, reason="invalid UTF-8", target=None)])

    def test_anchors_only_on_partial_checkout(self):
        (self.root / "forms.md").write_text("## Required State")
        source = self.root / "links.md"
        source.write_text("[Field](forms.md#required-state) [asset](missing.png)")
        report = self.report(0, "--anchors-only")
        self.assertEqual(report["omitted_path_warnings"], 1)
        self.assertNotIn("omitted_path_warnings", self.report(1, "--anchors"))
        (self.root / "forms.md").write_text("## Mandatory State")
        changed = self.report(1, "--anchors-only")
        self.assertEqual(changed["findings"], [
            dict(source="links.md", line=1, reason="missing anchor", target="forms.md#required-state")])
        self.assertEqual(changed["omitted_path_warnings"], 1)

    def test_anchors_only_keeps_errors(self):
        self.assertEqual(self.report(1, "--anchors-only", "--fail-empty")["problems"], 1)
        (self.root / "bad.md").write_bytes(b"\xff")
        (self.root / "doc.md").write_text('# A\n<a id="a"></a>\n\n[see](#a)')
        report = self.report(1, "--anchors-only")
        self.assertEqual([i["reason"] for i in report["findings"]], ["invalid UTF-8", "ambiguous anchor"])

    def test_anchors_only_explains_omissions(self):
        (self.root / "page.md").write_text("[missing](other.md#title) [outside](../other.md)")
        result = self.invoke("--anchors-only")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Path warnings omitted: 2", result.stdout)
        self.assertEqual(self.invoke("--anchors", "--anchors-only").returncode, 2)

    def test_bom(self):
        (self.root / "a.md").write_text("```\n[x](missing)\n```", encoding="utf-8-sig")
        self.assertEqual(self.report(0, "--fail-empty")["files"], 1)

    def test_skipped_directories(self):
        for folder in (".venv", ".git", "__pycache__", "node_modules"):
            skip = self.root / folder
            skip.mkdir()
            (skip / "a.md").write_text("[a](missing)")
        self.assertEqual(self.report(0)["files"], 0)

    def test_anchor_mode_omits_symlink_destinations(self):
        (self.root / "real.md").write_text("# Start")
        try:
            (self.root / "sub").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.invoke("--links-into", "sub").returncode, 2)
        (self.root / "read.md").write_text("[linked](sub/real.md#missing)")
        self.assertEqual(self.report(1, "--anchors")["findings"][0]["reason"], "symlink path")
        report = self.report(0, "--anchors-only")
        self.assertEqual(report["omitted_path_warnings"], 1)
        self.assertEqual(report["files"], 2)

    def test_hidden_source_link(self):
        (self.root / "real.md").touch()
        try:
            (self.root / "alias.md").symlink_to(self.root / "real.md")
            (self.root / "sub").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.report(0)["files"], 1)


if __name__ == "__main__":
    unittest.main()
