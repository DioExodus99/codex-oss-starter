import tempfile
import unittest
from pathlib import Path

from check_links import check


class LinkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "docs").mkdir()
        self.page = self.root / "docs" / "guide.md"

    def scan(self, text):
        self.page.write_text(text, encoding="utf-8")
        count, errors = check(self.root)
        self.assertEqual(count, 1)
        return [s.replace("\\", "/") for s in errors]

    def test_pasted_url_keeps_safe_spelling_and_protects_existing_escapes(self):
        from check_links import copyable_destination, targets

        safe = "v(2)/my%20guide.md?print=1&lang=en#setup"
        self.assertEqual(copyable_destination(safe), safe)
        encoded = copyable_destination("v%202/guide).md?print=1&lang=en#setup")
        self.assertEqual(encoded, "v%202/guide%29.md?print=1&lang=en#setup")
        self.assertEqual(list(targets([f'[read]({encoded} "title")'])), [(1, encoded)])
        self.assertIsNone(copyable_destination("guide.md?x=1&amp;y=2#setup"))
        self.assertIsNone(copyable_destination(" guide.md#setup"))

    def test_folder_lookup_cost_depends_on_path_depth(self):
        from check_links import enters_watched_folder

        class Watches(set):
            def __iter__(self):
                raise AssertionError("should not scan all watches per link")

        folders = Watches(self.root / str(i) for i in range(500))
        self.assertFalse(enters_watched_folder(self.root, "a.md", self.page, folders))
        self.assertTrue(enters_watched_folder(self.root, "a.md", self.root / "499", folders))
        self.assertFalse(enters_watched_folder(self.root, "a.md", self.root, folders))

    def test_missing_anchor_callback_uses_the_matching_document(self):
        from check_links import scan
        (self.root / "first.md").write_text("## Install")
        self.page.write_text("## Run\n\n[x](../first.md#instal) [ok](#run) [bad](#runx)")
        seen = []
        scan(self.root, anchors=True, on_missing_anchor=lambda item, path, fragment, counts:
             seen.append((path.name, fragment, sorted(counts))))
        self.assertEqual(seen, [("first.md", "instal", ["install"]), ("guide.md", "runx", ["run"])])

    def test_image_description_cannot_create_or_duplicate_an_anchor(self):
        from check_links import scan
        (self.page.parent / "icon.png").touch()
        self.page.write_text(
            '## Setup\n\n![<a name="setup"></a>](icon.png)\n'
            '[![<a id="ghost" href="hidden.md">label</a>][pic]](missing.md)\n'
            '[ok](#setup) [missing](#ghost)\n\n[pic]: icon.png\n')
        self.assertEqual(scan(self.root, anchors=True)[1], [
            ("docs/guide.md", 4, "missing", "missing.md"),
            ("docs/guide.md", 5, "missing anchor", "#ghost"),
        ])

    def test_reference_observer_gets_local_destinations_only(self):
        from check_links import scan
        self.page.write_text("[start][id] [outside](../../guide.md)\n\n[id]: ../index.md#go")
        seen = []
        scan(self.root, on_reference=lambda *args: seen.append(args))
        self.assertEqual(seen, [("docs/guide.md", 1, "../index.md#go",
                                 self.root.resolve() / "index.md", "go")])

    def test_verified_anchors_keep_raw_addresses_and_decoded_destinations(self):
        from check_links import scan
        dest = self.root / "my guide.MD"
        dest.write_text("## Café", encoding="utf-8")
        target = "/my%20guide.MD?lang=fr#caf%C3%A9"
        self.page.write_text(f"# Here\n[one](#here) [two]({target}) [three]({target})")
        seen = []
        references = []
        _, issues = scan(self.root, anchors=True, on_reference=lambda *a: references.append(a),
                         on_valid_anchor=lambda *a: seen.append(a))
        self.assertEqual(issues, [])
        self.assertEqual(seen, [("docs/guide.md", 2, "#here", self.page.resolve(), "here")] +
                         [("docs/guide.md", 2, target, dest.resolve(), "café")] * 2)
        self.assertEqual(seen, references)

    def test_malformed_bytes_never_match_literal_replacement_characters(self):
        from check_links import scan
        (self.root / "bad\ufffd.md").write_text("# Here")
        self.page.write_text('<a id="\ufffd"></a>\n\n'
                             '[bad](../bad%ff.md#here) [bad](#%ff) [nul](#%00)\n'
                             '[ok](../bad%EF%BF%BD.md#here) [ok](#%EF%BF%BD)\n'
                             '[outside](https://example.org/bad%ff.md#%ff)', encoding="utf-8")
        verified = []
        _, findings = scan(self.root, anchors=True, on_valid_anchor=lambda *a: verified.append(a[2]))
        self.assertEqual([(f.reason, f.target) for f in findings], [
            ("invalid path", "../bad%ff.md#here"), ("invalid fragment", "#%ff"),
            ("invalid fragment", "#%00")])
        self.assertEqual(verified, ["../bad%EF%BF%BD.md#here", "#%EF%BF%BD"])

    def test_path_errors_take_priority_over_fragment_encoding(self):
        from check_links import scan
        (self.root / "image.svg").touch()
        (self.root / "100%.md").touch()
        self.page.write_text("[bad](bad%00.md) [lost](lost.md#%ff) [out](../../out.md#%ff) "
                             "[asset](../image.svg#%ff) [literal](../100%.md) [ok](../100%25.md)")
        for mode in (False, True):
            _, findings = scan(self.root, anchors=mode)
            self.assertEqual([f.reason for f in findings], ["invalid path", "missing", "outside root"])

    def test_unverified_links_never_enter_the_anchor_inventory(self):
        from check_links import scan
        (self.root / "bad.md").write_bytes(b"\xff")
        (self.root / "image.svg").touch()
        (self.root / ".venv").mkdir()
        (self.root / ".venv" / "guide.md").write_text("# Here")
        self.page.write_text('# Here\n\n<a id="here"></a>\n\n'
                             '[ambiguous](#here) [lost](#gone) [plain](guide.md) '
                             '[missing](lost.md#here) [broken](../bad.md#here) '
                             '[ignored](../.venv/guide.md#here) [image](../image.svg#here) '
                             '[remote](https://example.org/#here) [outside](../../x#here)')
        seen = []
        _, issues = scan(self.root, anchors=True, on_valid_anchor=lambda *a: seen.append(a))
        self.assertCountEqual([item.reason for item in issues],
                              ["invalid UTF-8", "ambiguous anchor", "missing anchor",
                               "missing", "outside root"])
        self.assertEqual(seen, [])

    def test_virtual_assets_still_obey_the_folder_boundary(self):
        from check_links import scan
        self.page.write_text("[one](../a%20b.png) [two](../../escape) [three](missing.png)")
        checked = []

        def tracked(path):
            checked.append(path)
            return path == "a b.png"

        count, findings = scan(self.root, tracked=tracked)
        self.assertEqual(count, 1)
        self.assertEqual(checked, ["a b.png", "docs/missing.png"])
        self.assertEqual([f.reason for f in findings], ["outside root", "missing"])
        self.assertEqual(len(scan(self.root)[1]), 3)

    def test_directory_syntax_cannot_validate_a_file_or_its_heading(self):
        from check_links import scan
        (self.root / "photo").touch()
        self.page.write_text("# Intro\n[bad](guide.md/#intro) [encoded](../photo%2f?x=1)\n"
                             "[dot](../photo/.) [missing](absent/) [ok](guide.md#intro)\n"
                             "[folder](../docs/) [root](/) [here](./) [skip](https://example.org/file/)")
        for mode in (False, True):
            verified = []
            _, findings = scan(self.root, anchors=mode,
                               on_valid_anchor=lambda *args: verified.append(args[2]))
            self.assertEqual([(f.reason, f.target) for f in findings], [
                ("not a directory", "guide.md/#intro"), ("not a directory", "../photo%2f?x=1"),
                ("not a directory", "../photo/."), ("missing", "absent/")])
            self.assertEqual(verified, ["guide.md#intro"] if mode else [])

    def test_missing(self):
        self.assertEqual(self.scan("Title\n![graph](fig.png)"),
                         ["docs/guide.md:2: missing: fig.png"])

    def test_html_url_padding_only_affects_resolution(self):
        from check_links import scan

        (self.root / "docs" / "guide book.png").touch()
        self.page.write_text(
            '# Setup\n\nSee <a href=" #setup&#32;">setup</a> and <img src=" guide book.png ">.\n\n'
            '<div>\n<img src="guide book.png \n ">\n<a href="#setup%20">encoded</a>\n</div>\n\n'
            '[Markdown](<#setup >) <a href="#setup&nbsp;">literal</a>\n'
            '<a href=" missing.md ">missing</a>', encoding="utf-8")
        verified = []
        _, issues = scan(self.root, anchors=True, on_valid_anchor=lambda *args: verified.append(args[2]))
        self.assertEqual(verified, [" #setup "])
        self.assertEqual([(item.line, item.target) for item in issues], [
            (8, "#setup%20"), (11, "#setup "), (11, "#setup\u00a0"), (12, " missing.md ")])

    def test_html_image_checks_the_literal_filename_even_when_a_decoy_exists(self):
        image = self.page.parent / "photo&notebook.png"
        image.touch()
        tag = '<img src="photo&notebook.png">'
        self.assertEqual(self.scan(tag), [])
        image.rename(self.page.parent / "photo¬ebook.png")
        self.assertEqual(self.scan(tag), ["docs/guide.md:1: missing: photo&notebook.png"])

    def test_html_ids_and_name_keep_ampersands_before_words_and_equals(self):
        from check_links import scan

        self.page.write_text(
            '<div>\n<a id="x&copy=1" name="x&notebook"></a>\n</div>\n\n'
            '[one](#x&copy=1) [two](#x&notebook) [wrong](#x%C2%A9=1)', encoding="utf-8")
        _, errors = scan(self.root, anchors=True)
        self.assertEqual([(f.line, f.reason, f.target) for f in errors],
                         [(5, "missing anchor", "#x%C2%A9=1")])

    def test_picture_fallback_does_not_hide_missing_variant(self):
        (self.root / "docs" / "light.svg").touch()
        doc = '<picture>\n<source srcset="dark.svg 1x, https://example.org/image 2x">\n<img src="light.svg">\n</picture>'
        self.assertEqual(self.scan(doc), ["docs/guide.md:2: missing: dark.svg"])

    def test_directory_urls_keep_only_rendered_html_images(self):
        from check_links import scan

        (self.page.parent / "a.png").touch()
        tag = '<img src="a.png">'
        self.page.write_text(
            f'![{tag}](a.png) `{tag}` <!-- {tag} -->\n\n'
            f'~~~html\n{tag}\n~~~\n\n'
            '<source src="a.png">\n\n'
            'Live <IMG SRCSET="a.png 1x, https://example.org/b.png 2x">\n\n'
            '<picture>\n<img\n src="a.png" src="ignored.png">\n</picture>')
        count, findings = scan(self.root, directory_urls=True)
        self.assertEqual(count, 1)
        self.assertEqual([(item.line, item.site_path) for item in findings],
                         [(9, "docs/guide/a.png"), (12, "docs/guide/a.png")])

    def test_directory_url_lookup_errors_do_not_hide_later_links(self):
        from unittest.mock import patch
        from check_links import scan

        (self.page.parent / "shot.png").touch()
        self.page.write_text('<img src="shot.png">\n\n[broken](lost.md)')
        is_file = Path.is_file

        def blocked(path):
            if path == self.page.parent.resolve() / "guide" / "shot.png":
                raise PermissionError
            return is_file(path)

        with patch.object(Path, "is_file", blocked):
            _, findings = scan(self.root, directory_urls=True)
        self.assertEqual([(item.line, item.reason) for item in findings],
                         [(1, "invalid path at directory URL"), (3, "missing")])

    def test_directory_url_keeps_trailing_slash_requirements(self):
        from check_links import scan

        (self.page.parent / "images").mkdir()
        (self.page.parent / "guide").mkdir()
        (self.page.parent / "guide" / "images").touch()
        self.page.write_text('<img src="images%2F">')
        _, findings = scan(self.root, directory_urls=True)
        self.assertEqual([item.reason for item in findings], ["not a directory at directory URL"])

    def test_local(self):
        (self.root / "a b.txt").touch()
        self.assertEqual(self.scan("[a](../a%20b.txt#section) [b](</a b.txt>)"), [])

    def test_external_and_anchor(self):
        self.assertEqual(self.scan("[x](https://example.org) [y](#part)"), [])

    def test_examples(self):
        self.assertEqual(self.scan("`[a](x)`\n~~~py\n[b](x)\n~~~"), [])

    def test_escape(self):
        self.assertIn("outside root", self.scan("[x](../../outside)")[0])

    def test_destination_symlinks(self):
        (self.root / "asset.png").touch()
        try:
            (self.root / "shortcut").symlink_to(self.root, target_is_directory=True)
            (self.root / "alias").symlink_to(self.root / "asset.png")
        except OSError:
            self.skipTest("symlinks unavailable")
        for target in ("/shortcut/asset.png", "../%73hortcut/asset.png", "../alias",
                       "../shortcut/../asset.png"):
            with self.subTest(target=target):
                self.assertEqual(self.scan(f"[asset]({target})"),
                                 [f"docs/guide.md:1: symlink path: {target}"])
        self.assertEqual(self.scan("[original](../asset.png)"), [])

    def test_literal_code_in_api_headings(self):
        from check_links import scan
        self.page.write_text(
            "## Using `<Widget>`\n## `__init__`\n## `__init__`\n"
            "[ok](#using-widget) [first](#__init__) [second](#__init__-1)\n"
            "[stale](#init) [short](#using-)\n"
        )
        self.assertEqual(scan(self.root, anchors=True)[1], [
            ("docs/guide.md", 5, "missing anchor", "#init"),
            ("docs/guide.md", 5, "missing anchor", "#using-"),
        ])

    def test_emphasized_and_literal_api_heading_ids(self):
        from check_links import scan
        self.page.write_text(
            "## __user_id__\n## **user_id**\n"
            "## \\_\\_init\\_\\_\n## `__init__`\n"
            "[first](#user_id) [second](#user_id-1)\n"
            "[literal](#__init__) [code](#__init__-1)\n"
            "[stale](#__user_id__) [short](#_init_)\n"
        )
        self.assertEqual(scan(self.root, anchors=True)[1], [
            ("docs/guide.md", 7, "missing anchor", "#__user_id__"),
            ("docs/guide.md", 7, "missing anchor", "#_init_"),
        ])

    def test_heading_links_keep_destinations_and_use_visible_labels_for_ids(self):
        from check_links import scan
        self.page.write_text(
            '[first](#setup) [second](#setup-1) [third](#setup-2) [old](#setupinstall)\n\n'
            '## [Setup][Install]\n'
            '## [Setup](docs/v2(test)/guide.md "Read (more) now")\n'
            '## Setup\n\n'
            '[install]: guide.md\n'
        )
        self.assertEqual(scan(self.root, anchors=True)[1], [
            ("docs/guide.md", 1, "missing anchor", "#setupinstall"),
            ("docs/guide.md", 4, "missing", "docs/v2(test)/guide.md"),
        ])

    def test_heading_comments_do_not_create_ids_or_links(self):
        from check_links import scan
        self.page.write_text(
            '## Set<!-- <a id="setup"></a> [draft](gone.md) -->up\n'
            '## Setup<!-- omit in toc -->\n'
            '[first](#setup) [second](#setup-1) [gone](#setup-2)\n'
        )
        self.assertEqual(scan(self.root, anchors=True)[1],
                         [("docs/guide.md", 3, "missing anchor", "#setup-2")])

    def test_multiple(self):
        self.assertEqual(len(self.scan("[one](x) [two](y)")), 2)


class ParserTests(unittest.TestCase):
    def extract(self, doc):
        from check_links import targets
        return list(targets(doc.splitlines()))

    def test_code_preserves_examples_but_not_surrounding_markup(self):
        from check_links import sections
        text = ("## [`__init__`](api.md) and _methods_\n"
                "## Write `[label](url)` or `&amp;`\n"
                "## <em>Use</em> `` `<Tag>` `` now\n"
                "## <`Type`> and &`amp`;\n"
                "\nCall `__call__`\n---\n"
                "## \\`<b>bold</b> `unfinished _text_\n")
        self.assertEqual([s.anchor for s in sections(text.splitlines())], [
            "__init__-and-methods", "write-labelurl-or-amp", "use-tag-now",
            "type-and-amp", "call-__call__", "bold-unfinished-text",
        ])

    def test_heading_underscore_boundaries(self):
        from check_links import slug
        for title, expected in [
            ("_user_id_ and __api_v2__", "user_id-and-api_v2"),
            ("[__user_id__](api.md)", "user_id"),
            ("(_user_id_)", "user_id"),
            ("foo__key__bar", "foo__key__bar"),
            ("Raw _ fields _", "raw-_-fields-_"),
            ("_user_id", "_user_id"),
            (r"\_key_", "_key_"),
            (r"_key\_", "_key_"),
            (r"\\_key_", "key"),
            ("_`__init__`_", "__init__"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(slug(title), expected)

    def test_setext_underlines_are_relative_to_the_paragraph_container(self):
        from check_links import section_levels
        for first, prefix in (("10. ", "    "), ("10. ", "\t"), ("- - ", "    "),
                              ("- > ", "  > "), ("> 1. > ", ">    > ")):
            for marker, level in (("===", 1), ("-", 2), ("---", 2)):
                with self.subTest(first=first, prefix=prefix, marker=marker):
                    lines = [first + "Read", prefix + "this", prefix + marker, "", "# Read this"]
                    self.assertEqual(list(section_levels(lines)), [
                        ((1, "Read this", "read-this", 3), level),
                        ((5, "Read this", "read-this-1", 5), 1),
                    ])

    def test_divider_outside_a_paragraph_does_not_take_its_anchor(self):
        from check_links import sections
        for text in ("> Setup\n---", "- Setup\n---", "Setup\n> ---", "- > Setup\n  ---",
                     "> Setup\ncontinued\n===", "10. Setup\n   ---", "Title\n    ---"):
            with self.subTest(text=text):
                lines = (text + "\n\n# Setup").splitlines()
                self.assertEqual(list(sections(lines)), [(len(lines), "Setup", "setup", len(lines))])

    def test_divider_in_a_list_quote_cannot_become_heading_text(self):
        from check_links import sections
        for first, divider in (("- > Text", "***"), ("- > Text", "___"), ("- Text", "---")):
            with self.subTest(first=first, divider=divider):
                lines = [first, "  > " + divider, "  > Setup", "  > ==="]
                self.assertEqual(list(sections(lines)), [(3, "Setup", "setup", 4)])

    def test_quoted_list_underline_ends_prose_before_reference_definition(self):
        doc = "- > Guide\n  > ===\n  > [manual]: guide.md\n\n[manual]"
        self.assertEqual(self.extract(doc), [(5, "guide.md")])

    def test_closing_hashes_can_leave_an_empty_heading(self):
        from check_links import section_levels
        lines = ["# ###", "##\t#  ", "> ### ###", "- ####    ##", "## C# ###", "## C#"]
        parsed = [(h.title, h.anchor, level) for h, level in section_levels(lines)]
        self.assertEqual(parsed, [
            ("", "", 1), ("", "-1", 2), ("", "-2", 3), ("", "-3", 4),
            ("C#", "c", 2), ("C#", "c-1", 2),
        ])

    def test_heading_padding_preserves_literal_hashes_and_interior_spaces(self):
        from check_links import sections
        padding = " " * 8192
        lines = ["## Setup" + padding, "## Setup\t###" + padding,
                 "## API" + padding + "v2 ###", r"## Setup \###", "## API#\u00a0###"]
        self.assertEqual([h.title for h in sections(lines)], [
            "Setup", "Setup", "API" + padding + "v2", r"Setup \###", "API#\u00a0###",
        ])

    def test_section_levels_preserve_parsed_headings(self):
        from check_links import section_levels, sections
        lines = ("Guide\n=====\nAPI\n---\n~~~\n# Example\n~~~\n"
                 "  #### Actions\n> ### Help\n- ###### Links").splitlines()
        parsed = list(section_levels(lines))
        self.assertEqual([h for h, _ in parsed], list(sections(lines)))
        self.assertEqual([(h.title, level) for h, level in parsed], [
            ("Guide", 1), ("API", 2), ("Actions", 4), ("Help", 3), ("Links", 6),
        ])

    def test_heading_references_use_document_definitions_and_preserve_code(self):
        from check_links import sections
        text = ("## [`__init__`][API]<!--editor-->\n"
                "## `[Setup][api]`\n"
                "## [Setup][ghost]\n"
                "## [Setup][empty]\n\n"
                "[Café][a   pi]\n---\n\n"
                "~~~\n[ghost]: hidden\n~~~\n\n"
                "[api]: guide.md\n[empty]: <>\n[a pi]: other.md")
        self.assertEqual([(h.title, h.anchor) for h in sections(text.splitlines())], [
            ("`__init__`", "__init__"), ("`[Setup][api]`", "setupapi"),
            ("[Setup][ghost]", "setupghost"), ("Setup", "setup"), ("Café", "café"),
        ])

    def test_heading_names_only_strip_parsed_link_syntax(self):
        from check_links import sections
        text = ("## \\[Literal](file)\n"
                "## [A]<!--old-->(foo.md)\n"
                "## [Read [now]](guide.md) [later](more.md)\n"
                "## [![Badge](icon.svg)](release.md)\n"
                "## [Broken](not a destination)")
        self.assertEqual([h.anchor for h in sections(text.splitlines())], [
            "literalfile", "afoomd", "read-now-later", "badge", "brokennot-a-destination",
        ])

    def test_link_labels_do_not_form_new_html_tags(self):
        from check_links import sections, slug
        for title, expected in [("<[Widget](api.md)>", "widget"),
                                ("[<](a)api[>](b)", "api"),
                                ("<em>[Install](doc.md)</em>", "install"),
                                ("[Quick](guide.md)", "quick")]:
            with self.subTest(title=title):
                self.assertEqual(slug(title), expected)
                self.assertEqual(next(sections(["## " + title])).anchor, expected)

    def test_only_complete_inline_comments_leave_the_heading(self):
        from check_links import sections
        text = ("## A<!-- first --><!-- second -->B\n"
                "## Use `<!--note-->`<!-- editor -->\n"
                "## \\<!--visible-->\n"
                "## Unfinished<!--note\n\n"
                "Using <!-- `x` -->`<Widget>`\n---")
        headings = list(sections(text.splitlines()))
        self.assertEqual([h.anchor for h in headings],
                         ["ab", "use---note--", "--visible--", "unfinished--note", "using-widget"])
        self.assertEqual(headings[-1].title, "Using `<Widget>`")

    def test_anchor_counts_keep_generated_heading_context(self):
        from check_links import anchor_counts
        counts = anchor_counts(["# Home\n", "\n", "## Quick install\n"])
        section = counts.heading_sections["quick-install"]
        self.assertEqual((section.title, section.line), ("Quick install", 3))

    def test_gap(self):
        self.assertEqual(self.extract("[a]`x`(gone.md)"), [])
        self.assertEqual(self.extract("[a](gone.md)`x`"), [(1, "gone.md")])

    def test_code_and_unmatched_delimiters(self):
        self.assertEqual(self.extract("``[a](x)`` ` [b](y)"), [(1, "y")])

    def test_escaped_backtick_can_precede_an_inline_code_span(self):
        text = r"Write \``[example](sample.md)` then [real](guide.md) and `code`"
        self.assertEqual(self.extract(text), [(1, "guide.md")])
        multiline = r"Write \```[a](x)" + "\n![b](y)`` [read](doc.md)"
        self.assertEqual(self.extract(multiline), [(2, "doc.md")])
        self.assertEqual(self.extract(r"Two \\``[a](x)` [b](y)"), [(1, "x"), (1, "y")])
        self.assertEqual(self.extract(r"Close ``[a](x)\`` [b](y)"), [(1, "y")])

    def test_escaped_backtick_before_literal_heading_markup(self):
        from check_links import anchor_ids
        title = r'## Try \``<a id="fake">` then [real](guide.md)'
        self.assertEqual(anchor_ids([title]), {"try-a-idfake-then-real"})

    def test_quoted_fence(self):
        self.assertEqual(self.extract("> ~~~\n> [a](x)\n> ~~~\n[b](y)"), [(4, "y")])

    def test_indented_example(self):
        self.assertEqual(self.extract("    [a](x)\n\n[b](y)"), [(3, "y")])

    def test_balanced(self):
        self.assertEqual(self.extract("![a [b]](x(y(z)).png 't')"), [(1, "x(y(z)).png")])

    def test_inline_skips_prose_and_keeps_exact_link_offsets(self):
        from check_links import inline

        class Counted(str):
            reads = 0

            def __getitem__(self, key):
                self.reads += 1
                return super().__getitem__(key)

        prose = "A long introduction. " * 500
        prefix = prose + r"\[escaped](skip) " + "`[example](skip)` " + prose
        text = Counted(prefix + "![Map](map.png) " + prose + '[Read](guide.md)')
        self.assertEqual(inline(text, {}), [(len(prefix) + 1, "map.png"), (text.index("[Read]"), "guide.md")])
        self.assertLess(text.reads, 500)

    def test_heading_only_page_needs_no_second_block_parse(self):
        from unittest.mock import patch
        from check_links import anchor_counts, content

        lines = ["# Setup", "Read [this](#setup)", "## Setup"]
        with patch("check_links.content", wraps=content) as parse:
            self.assertEqual(anchor_counts(iter(lines)), {"setup": 1, "setup-1": 1})
            self.assertEqual(parse.call_count, 1)
        self.assertEqual(anchor_counts(lines + ['<a id="setup"></a>']), {"setup": 2, "setup-1": 1})

    def test_unfinished_links_do_not_rescan_the_entire_suffix(self):
        from check_links import inline

        class Counted(str):
            reads = 0

            def __getitem__(self, key):
                self.reads += 1
                return super().__getitem__(key)

        prefix = "[draft](unfinished(part)" * 300
        text = Counted(prefix + "[ok](guide.md)")
        self.assertEqual(inline(text, {}), [(len(prefix), "guide.md")])
        self.assertLess(text.reads, 20 * len(text))

    def test_unfinished_links_preserve_inner_destinations_and_references(self):
        prefix = "[draft](" * 50
        for suffix, expected in [
            (r"[ok](a\)b(c).md)", "a)b(c).md"),
            ('[ok](guide.md "title")', "guide.md"),
            ("[ok](<a(b c.md>)", "a(b c.md"),
            ("[ok](  a.md)", "a.md"),
            ("[ok](broken\n\n[ok]: ref.md", "ref.md"),
        ]:
            with self.subTest(suffix=suffix):
                self.assertEqual(self.extract(prefix + suffix), [(1, expected)])
        self.assertEqual(self.extract(prefix + "[ok](\n  guide.md)\n[ok](x)"),
                         [(1, "guide.md"), (3, "x")])

    def test_only_complete_markdown_entities_change_a_destination(self):
        for token, expected in [
            ("&copycat;", "&copycat;"), ("&notebook;", "&notebook;"),
            ("&copy", "&copy"), ("&copy;", "©"), ("&amp;copy;", "&copy;"),
            (r"\&copy;", "&copy;"), ("&#169;", "©"), ("&#xA9;", "©"),
        ]:
            with self.subTest(token=token):
                text = f"[a](a{token}.md) [b][ref]\n\n[ref]: a{token}.md"
                self.assertEqual(self.extract(text), [(1, f"a{expected}.md")] * 2)

    def test_query_words_do_not_collapse_two_distinct_heading_ids(self):
        from check_links import sections
        text = ("## Search ?q=blue&copy=1\n"
                "## Search ?q=blue&not=1\n"
                "## Search ?q=blue&copy=1\n")
        self.assertEqual([s.anchor for s in sections(text.splitlines())],
                         ["search-qbluecopy1", "search-qbluenot1", "search-qbluecopy1-1"])

    def test_decode_heading_entities_once_outside_literal_code(self):
        from check_links import slug
        for title, expected in [
            ("Use &copy; now", "use--now"),
            ("Use &copycat; now", "use-copycat-now"),
            (r"Use \&copy; now", "use-copy-now"),
            (r"Use \\&copy; now", "use--now"),
            ("Use &amp;copy; now", "use-copy-now"),
            ("Use &#65; and &#x42;", "use-a-and-b"),
            ("Use &#65 and &#00000066;", "use-65-and-00000066"),
            (r"Use `\_init` and `\&copy;`", "use-_init-and-copy"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(slug(title), expected)

    def test_entities_and_escapes(self):
        self.assertEqual(self.extract(r"[x\]](a&amp;b\(c\) (title))"), [(1, "a&b(c)")])

    def test_comment(self):
        self.assertEqual(self.extract("<!--\n[a](x)\n-->\n[b](y)"), [(4, "y")])

    def test_continuation(self):
        self.assertEqual(self.extract("[a](x) [b](\n y) [c](z)"), [(1, "x"), (1, "y"), (2, "z")])

    def test_no_bridge_across_blank(self):
        self.assertEqual(self.extract("[a](\n\nfile.md)"), [])

    def test_forward_and_repeated(self):
        self.assertEqual(self.extract("[read][a] ![photo][A]\n\n[a]: pic.png"),
                         [(1, "pic.png"), (1, "pic.png")])

    def test_duplicate_and_collapsed(self):
        self.assertEqual(self.extract("[x]: one.md\n[X]: two.md\n\n[x][] [x]"),
                         [(4, "one.md"), (4, "one.md")])

    def test_mixed_menu_preserves_reference_order_and_use_line(self):
        text = ("[Server][srv] | [Client][] | [Daemon][srv] | [Home](#home)\n\n"
                "[client]: guide.md#setup\n[srv]: guide.md#setup-1")
        self.assertEqual(self.extract(text), [(1, "guide.md#setup-1"), (1, "guide.md#setup"),
                                              (1, "guide.md#setup-1"), (1, "#home")])

    def test_spaces_and_titles(self):
        self.assertEqual(self.extract('[ref][A  B]\n\n[a b]: <a b.md> "title"'),
                         [(1, "a b.md")])

    def test_unused_or_malformed(self):
        self.assertEqual(self.extract("[x][z]\n\n[z] :file.md\n[k]: unused.md"), [])

    def test_hidden_definitions(self):
        self.assertEqual(self.extract("[x]\n\n~~~\n[x]: a\n~~~\n    [x]: b\n<!--\n[x]: c\n-->"), [])

    def test_code_and_explicit_link(self):
        self.assertEqual(self.extract("`[x]` [x](direct.md)\n\n[x]: other.md"),
                         [(1, "direct.md")])

    def test_blank_line_required(self):
        self.assertEqual(self.extract("paragraph [x]\n[x]: not-a-definition"), [])

    def test_no_intervening_block(self):
        self.assertEqual(self.extract("[x](\n~~~\n~~~\nfile.md)"), [])

    def test_definition_on_next_line(self):
        self.assertEqual(self.extract("[a][t]\n\n[t]:\n  <manual draft.md> 'memo'"), [(1, "manual draft.md")])
        self.assertEqual(self.extract("[t]\n\n[t]:\n\nmissing"), [])

    def test_definition_after_structural_breaks(self):
        for prefix in ("## Title", "#", "---", "***", "___", "intro\n---"):
            with self.subTest(prefix=prefix):
                self.assertEqual([p for _, p in self.extract(prefix + "\n[id]: path\n\n[id]")], ["path"])

    def test_heading_and_rule_close_paragraph(self):
        self.assertEqual(self.extract("# Title\n    [example](hidden)\n***\n    [ex](hidden)"), [])

    def test_quote_depth(self):
        self.assertEqual(self.extract("> > ~~~\n> > [x](hidden)\n> [guide](path)"), [(3, "path")])

    def test_list_fence(self):
        for bullet in ("- ", "* ", "+ ", "12. "):
            with self.subTest(bullet=bullet):
                indent = " " * len(bullet)
                text = f"{bullet}```md\n{indent}[x](hidden)\n{indent}```\n[guide](path)"
                self.assertEqual(self.extract(text), [(4, "path")])

    def test_exit_unclosed_list_fence(self):
        self.assertEqual(self.extract("- ~~~\n  [x](hidden)\n[guide](path)"), [(3, "path")])

    def test_fenced_quote_inside_list_keeps_only_live_targets_and_headings(self):
        from check_links import anchor_ids
        for outer, bullet, quote in (("", "- ", "> "), ("> ", "1. ", "> > "), ("", "10) ", "> ")):
            with self.subTest(outer=outer, bullet=bullet, quote=quote):
                prefix = outer + " " * len(bullet) + quote
                body = ["## Fake", "[example](sample.md)", "> ~~~", '<a id="ghost" href="x">',
                        "~~~~", "## Real", "[live](guide.md)"]
                text = outer + bullet + quote + "~~~md\n" + "\n".join(prefix + row for row in body)
                self.assertEqual(self.extract(text), [(8, "guide.md")])
                self.assertEqual(anchor_ids(text.splitlines()), {"real"})

    def test_list_quote_fence_stops_at_either_container_boundary(self):
        for end in ("  [live](guide.md)", "> [live](guide.md)", "- [live](guide.md)"):
            with self.subTest(end=end):
                doc = "- > ```\n  > [example](sample.md)\n" + end
                self.assertEqual(self.extract(doc), [(3, "guide.md")])

    def test_quote_fence_on_list_continuation(self):
        doc = ("10. Release notes\n    > ```md\n    > [demo](hidden)\n    > ```\n"
               "    > [live](guide.md)")
        self.assertEqual(self.extract(doc), [(5, "guide.md")])

    def test_list_inside_a_quoted_list_continuation(self):
        doc = ("- Notes\n  > - ~~~\n  >   [demo](hidden)\n  >   ~~~\n"
               "  > - [x] [live](guide.md)\n\n[x]: checkbox.md")
        self.assertEqual(self.extract(doc), [(5, "guide.md")])

    def test_quoted_list_blank_line_ends_paragraph(self):
        doc = "- Notes\n  > Example\n  >\n  >     [demo](hidden)\n  > [live](guide.md)"
        self.assertEqual(self.extract(doc), [(5, "guide.md")])

    def test_list_definition(self):
        self.assertEqual(self.extract("- [id]: file\n\n[read][id]"), [(3, "file")])

    def test_picture_images(self):
        doc = ('<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="dark.svg">\n'
               '  <img src="fallback.png" srcset="small.png 320w, wide.png 640w">\n</picture>')
        self.assertEqual(self.extract(doc), [(2, "dark.svg"), (3, "fallback.png"),
                                             (3, "small.png"), (3, "wide.png")])

    def test_inline_source_and_descriptors(self):
        self.assertEqual(self.extract('See <SOURCE SRCSET="one.png 1x, two.png 2x"> here'),
                         [(1, "one.png"), (1, "two.png")])

    def test_preserve_url_commas(self):
        doc = '<img srcset="data:image/png;base64,AAAA 1x, chart,a.png 2x, large.png 3x">'
        self.assertEqual(self.extract(doc), [(1, "data:image/png;base64,AAAA"),
                                             (1, "chart,a.png"), (1, "large.png")])

    def test_srcset_opening_line(self):
        doc = 'Text\n\n<img\n  srcset="small.png,\n  regular.png 2x,\n  large.png 3x">'
        self.assertEqual(self.extract(doc), [(3, "small.png"), (3, "regular.png"), (3, "large.png")])

    def test_srcset_skips_descriptors(self):
        self.assertEqual(self.extract('<img srcset=" ,, small.png 1x, a.png f(x,y), b.png 3x, ">'),
                         [(1, "small.png"), (1, "a.png"), (1, "b.png")])

    def test_repeated_anchor_attributes_use_the_first_value_per_name(self):
        from check_links import anchor_counts

        tag = '<a ID="one" id="two" name="three" NAME="four" href="a" href="b"></a>'
        for line, doc in [(1, "See " + tag), (2, "<div>\n" + tag + "\n</div>")]:
            with self.subTest(doc=doc):
                self.assertEqual(anchor_counts(doc.splitlines()), {"one": 1, "three": 1})
                self.assertEqual(self.extract(doc), [(line, "a")])

    def test_empty_first_anchor_attribute_still_counts_as_present(self):
        from check_links import anchor_counts

        for attr in ('id="" id="other"', 'name NAME="other"'):
            with self.subTest(attr=attr):
                self.assertEqual(anchor_counts([f'<a {attr}></a>']), {})

    def test_only_first_attribute(self):
        self.assertEqual(self.extract('<img srcset="first.png" srcset="other.png" src="last.png">'),
                         [(1, "first.png"), (1, "last.png")])

    def test_srcset_code_and_comments(self):
        tag = '<source srcset="dark.svg">'
        for template in ('<!-- {} -->', '`{}`', '~~~html\n{}\n~~~', '    {}', '<script>{}</script>'):
            self.assertEqual(self.extract(template.format(tag)), [])

    def test_unrelated_tags_and_empty_attributes(self):
        for doc in ('<a srcset="a.png">x</a>', '<span srcset="b.png">', '<img srcset="">',
                    '<source srcset="   , ,">', '<img srcset>'):
            self.assertEqual(self.extract(doc), [])

    def test_html_attribute_entity_boundaries(self):
        doc = ('See <a href="a&copy=1&amp;lang=en">guide</a>\n\n'
               '<picture>\n<source srcset="a&notin.png 1x, b&notin;.png 2x">\n'
               '<img src="x&amp;copy;&#38;copy=2" srcset="a&copy2.png, b&copy.png">\n</picture>')
        self.assertEqual(self.extract(doc), [
            (1, "a&copy=1&lang=en"), (4, "a&notin.png"), (4, "b∉.png"),
            (5, "x&copy;&copy=2"), (5, "a&copy2.png"), (5, "b©.png")])

    def test_srcset_entities_and_media(self):
        self.assertEqual(self.extract('<source src="clip.mp4">\n<img srcset="a&amp;b.png">'),
                         [(1, "clip.mp4"), (2, "a&b.png")])

    def test_block_html(self):
        for tag in ("div", "table", "pre", "script", "style", "textarea"):
            with self.subTest(tag=tag):
                text = f"<{tag}>\n[a](hidden)\n</{tag}>\n\n[b](show)"
                self.assertEqual(self.extract(text), [(5, "show")])

    def test_fence_keeps_literal_quote_mark(self):
        self.assertEqual(self.extract("~~~\n> ~~~\n[a](hidden)\n~~~\n[x](y)"), [(5, "y")])

    def test_code_block_does_not_define(self):
        self.assertEqual(self.extract("    [id]:\n    a.md\n\n[id]"), [])

    def test_no_definition_from_heading_text(self):
        self.assertEqual(self.extract("# [id]: x\n\n[id]"), [])

    def test_indented_after_list_bullet(self):
        self.assertEqual(self.extract("-     [eg](x)"), [])

    def test_ordinary_tag_inside_prose(self):
        self.assertEqual(self.extract("see <em>[doc](guide)</em>"), [(1, "guide")])

    def test_multiline_positions(self):
        self.assertEqual(self.extract("[one](a) [two\nlines](b)\n[three](c)"),
                         [(1, "a"), (1, "b"), (3, "c")])

    def test_multiline_title(self):
        self.assertEqual(self.extract("[x](a.md\n  'A title')\n[z](t)"), [(1, "a.md"), (3, "t")])

    def test_code_on_two_lines(self):
        self.assertEqual(self.extract("before ``x\n[ex](a)`` [real](b)"), [(2, "b")])

    def test_comments_continue(self):
        self.assertEqual(self.extract("see <!--\n[ex](a) --> [real](b)"), [(2, "b")])

    def test_new_paragraph_resets(self):
        self.assertEqual(self.extract("before `x\n\n[real](b)`"), [(3, "b")])
        self.assertEqual(self.extract("[a\n# b](c)"), [])

    def test_nested_links(self):
        self.assertEqual(self.extract("[see [inner](a)](b)"), [(1, "a")])

    def test_linked_image(self):
        self.assertEqual(self.extract("[![alt](pic.png)](guide)"), [(1, "guide"), (1, "pic.png")])

    def test_image_description_link_disables_outer_link_but_not_other_badges(self):
        doc = ("[![Build [CI]](badge.svg)](build.md) [![Tests](tests.svg)](tests.md)\n"
               "[![See [terms](license.md)](icon.svg)](release.md) [Guide](guide.md)")
        expected = [(1, "badge.svg"), (1, "tests.md"), (1, "tests.svg"),
                    (2, "icon.svg"), (2, "guide.md")]
        self.assertEqual(self.extract(doc + "\n\n[CI]: ci.md"), expected)
        self.assertEqual(self.extract(doc), [(1, "build.md"), *expected])

    def test_only_resolved_description_links_disable_outer_links(self):
        doc = (r"[![Build \[CI\]](one.svg)](one.md) [![Build `[CI]`](two.svg)](two.md)"
               "\n[![Build [CI]][badge]][report]\n\n"
               "[CI]: ci.md\n[badge]: three.svg\n[report]: report.md")
        # The last [report] still resolves as a standalone shortcut after the image.
        self.assertEqual(self.extract(doc), [
            (1, "one.md"), (1, "one.svg"), (1, "two.md"), (1, "two.svg"),
            (2, "three.svg"), (2, "report.md"),
        ])

    def test_alt_label_hides_link(self):
        self.assertEqual(self.extract("![example [alt](a)](pic.png)"), [(1, "pic.png")])

    def test_image_reference_forms_hide_only_their_own_anchors(self):
        from check_links import anchor_counts
        tag = '<a id="here"></a>'
        for ref, label in (("[pic]", "pic"), ("[]", tag), ("", tag)):
            with self.subTest(ref=ref):
                text = f'{tag} ![{tag}]{ref} {tag}\n\n[{label}]: icon.png'
                self.assertEqual(anchor_counts(iter(text.splitlines())), {"here": 2})

    def test_incomplete_image_keeps_visible_tags_but_not_nested_image_tags(self):
        from check_links import anchor_counts
        text = ('![<a id="outer"></a> ![<a name="inner"></a>](leaf.png)][undefined]\n'
                '\\![<a name="escaped"></a>](leaf.png)\n'
                '![<a id="unclosed"></a>')
        self.assertEqual(anchor_counts(text.splitlines()), {"outer": 1, "escaped": 1, "unclosed": 1})

    def test_empty_link(self):
        self.assertEqual(self.extract("[empty]() [x](<>) [ok](doc)"), [(1, ""), (1, ""), (1, "doc")])

    def test_empty_definition_value(self):
        self.assertEqual(self.extract("[a]\n\n[a]:"), [])

    def test_unclosed_inline_comment(self):
        self.assertEqual(self.extract("x <!-- [a](x)"), [(1, "x")])

    def test_incomplete_link(self):
        self.assertEqual(self.extract("[hi](\n\n[there](ok)"), [(3, "ok")])

    def test_quoted_break(self):
        self.assertEqual(self.extract("> [x](\n> abc)\n> [y](\nplain)"), [(1, "abc"), (3, "plain")])

    def test_failed_definition_is_still_prose(self):
        doc = '[x]:\n  bad "title" [ref][x]\n\n[x]: ok'
        self.assertEqual(self.extract(doc), [(1, 'ok'), (2, 'ok')])

    def test_definition_cannot_consume_a_rule(self):
        self.assertEqual(self.extract("[x]:\n---\n\n[x]"), [])

    def test_fallback_at_blank_line_and_eof(self):
        self.assertEqual(self.extract("[x]:\n\n[x]: ok\n\n[x]:"), [(1, "ok"), (5, "ok")])

    def test_wrapped_duplicate(self):
        doc = "[a][x]\n\n[x]:\n   doc.md\n[x]: later"
        self.assertEqual(self.extract(doc), [(1, "doc.md")])

    def test_inline_anchor(self):
        self.assertEqual(self.extract('go <a href="a&amp;b.md">now</a> [x](ok)'),
                         [(1, 'a&b.md'), (1, 'ok')])

    def test_html_opening_line(self):
        self.assertEqual(self.extract('<div>\n<a\nhref="a">link</a>\n<IMG SRC=pic.png>\n</div>'),
                         [(2, "a"), (4, "pic.png")])

    def test_html_multiline_attribute(self):
        self.assertEqual(self.extract('<a href="a\nb">'), [(1, "a\nb")])

    def test_tags_in_comments_and_examples(self):
        for template in ('<!-- {} -->', '`{}`', '~~~html\n{}\n~~~', '    {}', '<script>{}</script>'):
            with self.subTest(template=template):
                self.assertEqual(self.extract(template.format('<img src="hidden">')), [])

    def test_html_attribute_is_not_link_syntax(self):
        self.assertEqual(self.extract('[label <i title="](fake)">'), [])
        self.assertEqual(self.extract('[label <https://example.org/?q=](fake)>'), [])

    def test_quoted_angle_dest_is_not_html(self):
        self.assertEqual(self.extract('[x](<doc>)'), [(1, "doc")])

    def test_nonbreaking_space_is_path_text(self):
        self.assertEqual(self.extract('[a](one\u00a0two)'), [(1, "one\u00a0two")])

    def test_mixed_html_is_not_markdown(self):
        self.assertEqual(self.extract('<div>\n[example](x)\n<a href="y">real</a>\n</div>'), [(3, "y")])

    def test_non_link_attributes(self):
        self.assertEqual(self.extract('go <a name="section">Hi</a> <img alt="preview">'), [])

    def test_attributes_need_separation(self):
        self.assertEqual(self.extract('<a href="a"name="b">'), [])
        self.assertEqual(self.extract('<a href="a" name="b">'), [(1, "a")])

    def test_named_reference_split_in_two(self):
        self.assertEqual(self.extract("[My\n  Notes]: path\n\n[read][my notes]"), [(4, "path")])

    def test_footnote_prose_is_not_a_path_and_citations_do_not_duplicate_links(self):
        text = ("Read [^A] or [^b]. See [^a] again.\n\n"
                "[^a]: [guide](guide.md#start)\n[^b]: verified\n[^unused]: [x](hidden.md)\n"
                "[^a]: [duplicate](other.md)\n\n[ordinary][^]\n\n[^]: normal.md")
        self.assertEqual(self.extract(text), [(3, "guide.md#start"), (8, "normal.md")])

    def test_footnote_links_keep_source_order_and_reference_definitions(self):
        text = ("[^a]:\n    ![diagram](a.png)\n\n    [read][guide]\n\n"
                "Read [^b] then [^a] and [here](index.md).\n\n"
                "[^b]: [other](more.md)\n\n[guide]: guide.md")
        self.assertEqual(self.extract(text),
                         [(2, "a.png"), (4, "guide.md"), (6, "index.md"), (8, "more.md")])

    def test_alert_and_footnote_menu_links_keep_their_line_numbers(self):
        row = "[One](guide.md#one) | [Two][b]"
        page = f"> [!NOTE]\n> {row}\n\nSee [^nav].\n\n[^nav]: {row}\n\n[b]: guide.md#two"
        self.assertEqual(self.extract(page), [(2, "guide.md#one"), (2, "guide.md#two"),
                                              (6, "guide.md#one"), (6, "guide.md#two")])

    def test_footnote_examples_and_escaped_mentions_do_not_activate_notes(self):
        from check_links import anchor_ids
        text = (r"Read [^a]. `[^b]` \[^c]" + "\n\n~~~\n[^d]\n~~~\n\n"
                "[^a]: <a id='here'></a>\n\n    ~~~\n    [hidden](sample.md)\n    ~~~\n\n"
                "[^b]: <a id='there'></a> [hidden](b.md)\n"
                "[^c]: [hidden](c.md)\n[^d]: [hidden](d.md)")
        self.assertEqual(self.extract(text), [])
        self.assertEqual(anchor_ids(text.splitlines()), {"here"})

    def test_footnotes_do_not_join_inline_code_across_blocks(self):
        text = "Read [^a] [^b] `\n\n[^a]: [one](a.md) `\n[^b]: [two](b.md) `"
        self.assertEqual(self.extract(text), [(3, "a.md"), (4, "b.md")])

    def test_unused_footnote_does_not_swallow_a_link_after_a_fence(self):
        text = "[^a]: Example\n\n    ~~~\n    [code](x.md)\n    ~~~\n[after](kept.md)"
        self.assertEqual(self.extract(text), [(6, "kept.md")])

    def test_multiline_title_before_next_reference(self):
        self.assertEqual(self.extract("[a]: first\n 'Notes'\n[b]: second\n\n[a] [b]"),
                         [(5, "first"), (5, "second")])

    def test_title_with_multiple_lines(self):
        self.assertEqual(self.extract("[a]: first 'word\nline\nmore'\n\n[a]"), [(5, "first")])

    def test_reference_title_starts_below_the_destination_and_wraps(self):
        from check_links import anchor_ids
        for dest in ("guide.md", "\n  <guide.md>"):
            for quote in ('"', "'"):
                text = (f"[read][api] [next]\n\n[api]: {dest}\n"
                        f"  {quote}[demo](gone.md)\n  footer{quote}\n[next]: more.md")
                self.assertEqual(self.extract(text), [(1, "guide.md"), (1, "more.md")])
        doc = '[api]: guide.md\n  (<a id="example"></a>\n  footer)\n\n[api]'
        self.assertEqual(anchor_ids(doc.splitlines()), set())
        self.assertEqual(self.extract(doc), [(5, "guide.md")])

    def test_numbered_steps_in_reference_titles_are_not_links(self):
        for marker in ("2.", "0)", "02)"):
            for start in (" ", "\n  "):
                with self.subTest(marker=marker, start=start):
                    text = (f'[Read][a]\n\n[a]: guide.md{start}"1. Read [example](example.md)\n'
                            f'  {marker} Open the app"\n[next]: other.md\n\n[next]')
                    self.assertEqual(self.extract(text),
                                     [(1, "guide.md"), (len(text.splitlines()), "other.md")])
                    self.assertIn((3 + start.count("\n"), "example.md"),
                                  self.extract(text.replace('app"', 'app')))

    def test_list_markers_in_titles_respect_containers(self):
        for prefix, continuation in (("> ", "> "), ("- ", "  "), ("1. ", "   "), ("- > ", "  > ")):
            with self.subTest(prefix=prefix):
                first = f'[Read][a]\n\n{prefix}[a]: guide.md "Read [example](example.md)\n'
                self.assertEqual(self.extract(first + continuation + '2. Open"'), [(1, "guide.md")])
                self.assertEqual(self.extract(first + '2. Open"'), [(3, "example.md")])

    def test_reference_titles_end_at_actual_lists(self):
        first = '[Read][a]\n\n[a]: guide.md\n  "Read [example](example.md)\n'
        for marker in ("1.", "1)", "01.", "+", "-", "*"):
            with self.subTest(marker=marker):
                self.assertEqual(self.extract(first + marker + ' Open"'),
                                 [(1, "guide.md"), (4, "example.md")])
        for marker in ("1.", "+", "*"):
            self.assertEqual(self.extract(first + marker + '\n  Open"'), [(1, "guide.md")])
        self.assertEqual(self.extract(first + '-\n  Open"'), [(1, "guide.md"), (4, "example.md")])

    def test_unclosed_wrapped_title_preserves_the_following_link(self):
        text = '[read][api]\n\n[api]: guide.md\n  "[demo](gone.md)\n  footer'
        self.assertEqual(self.extract(text), [(1, "guide.md"), (4, "gone.md")])

    def test_reference_title_stops_at_a_block_boundary(self):
        for boundary in ("<div>", "<menu>", "<pre>", "<!-- comment -->", "<!DOCTYPE html>",
                         "<?xml version='1.0'?>", "<![CDATA[hello]]>", "==="):
            with self.subTest(boundary=boundary):
                text = ('[read][api]\n\n[api]: guide.md\n  "first\n' + boundary +
                        '\n<a href=visible.md>read</a>\n  last"')
                self.assertEqual(self.extract(text), [(1, "guide.md"), (6, "visible.md")])
        inline = '[read][api]\n\n[api]: guide.md\n  "first\n<img src=hidden.png>\n  last"'
        self.assertEqual(self.extract(inline), [(1, "guide.md")])
        self.assertEqual(self.extract("[read][api]\n\n[api]:\n<iframe>"), [])

    def test_malformed_continuation_keeps_previous_valid_entry(self):
        self.assertEqual(self.extract("[a]: first\n 'unfinished\n\n[a]"), [(4, "first")])

    def test_empty_line_inside_label(self):
        self.assertEqual(self.extract("[a\n\nb]: path\n\n[a b]"), [])

    def test_empty_angle_definition_shadows_duplicate(self):
        doc = "[read][id]\n\n[id]: <>\n\n[id]: later.md"
        self.assertEqual(self.extract(doc), [(1, "")])

    def test_bare_label_colon_is_not_a_definition(self):
        self.assertEqual(self.extract("[read][id]\n\n[id]:\n\n[id]: later.md"),
                         [(1, "later.md"), (3, "later.md")])

    def test_partial_tab_indentation(self):
        for prefix in (" \t", "  \t", "   \t", "-\t\t"):
            with self.subTest(prefix=prefix):
                self.assertEqual(self.extract(prefix + "code [ex](a)"), [])

    def test_tab_on_list_continuation(self):
        self.assertEqual(self.extract("  - one\n\n\t[real](x)"), [(3, "x")])

    def test_standalone_html_tag_ends_at_blank(self):
        self.assertEqual(self.extract("<em>\n[ex](skip)\n</em>\n\n[doc](show)"), [(5, "show")])

    def test_inline_html_tag_does_not_interrupt_prose(self):
        self.assertEqual(self.extract("intro\n<em>\n[x](show)\n</em>"), [(3, "show")])

    def test_list_nesting_and_code(self):
        self.assertEqual(self.extract("- - -     [ex](skip)\n\n[doc](show)"), [(3, "show")])

    def test_tabs_preserved_in_real_paths(self):
        self.assertEqual(self.extract('<img src="a\tb">'), [(1, "a\tb")])

    def test_only_display_escapes_nonprinting_characters(self):
        from check_links import Finding, display_text
        finding = Finding("東京\tfile.md", 2, "missing", "x\u2028y.md")
        self.assertEqual(finding.message(), "東京\tfile.md:2: missing: x\u2028y.md")
        self.assertEqual(display_text(finding.message()), r"東京\tfile.md:2: missing: x\u2028y.md")
        self.assertEqual(display_text(r"x\u2028y.md"), r"x\\u2028y.md")

    def test_lazy_quote_continuation(self):
        self.assertEqual(self.extract("> note\n    [a](x)"), [(2, "x")])
        self.assertEqual(self.extract("> note\n\n    [a](x)"), [])

    def test_list_continuation_indent_returns(self):
        self.assertEqual(self.extract("  - one\ntext\n\n    [a](x)"), [(4, "x")])

    def test_list_returns_to_parent(self):
        self.assertEqual(self.extract("  - one\n    - two\n\n    [a](x)"), [(4, "x")])

    def test_doctype_does_not_swallow_next_line(self):
        self.assertEqual(self.extract("<!DOCTYPE html> [a](skip)\n[b](ok)"), [(2, "ok")])

    def test_closing_tag_cannot_have_attributes(self):
        self.assertEqual(self.extract('</a href="wrong">\n[a](right)'), [(2, "right")])

    def test_heading_starts_new_paragraph_after_quote(self):
        self.assertEqual(self.extract("> [a](\n# open)"), [])

    def test_sibling_list_after_code_block(self):
        self.assertEqual(self.extract("- ~~~\n  [example](x)\n- [real](z)"), [(3, "z")])

    def test_definition_ending_in_backslash(self):
        self.assertEqual(self.extract("[a]\n\n[a]: tail\\"), [(1, "tail\\")])

    def test_definition_newline_followed_by_rule(self):
        self.assertEqual(self.extract("[a]\n\n[a]: tail\\\n----"), [(1, "tail\\")])

    def test_reference_label_normalizes_line_endings(self):
        self.assertEqual(self.extract("[a]: wrong\n[a b]: right\n\n[a][A\n  B]"), [(4, "right")])

    def test_multiline_label_suppresses_shortcut(self):
        self.assertEqual(self.extract("[a]: path\n\n[a][unresolved\nlabel]"), [])

    def test_setext_heading_precedes_definition(self):
        self.assertEqual(self.extract("Heading\n====\n[a]: path\n\n[a]"), [(5, "path")])

    def test_unclosed_angle_definition(self):
        self.assertEqual(self.extract("[a]: <test\n\n[a]"), [])

    def test_unbalanced_definition(self):
        self.assertEqual(self.extract("[a]: file(word\n\n[a]"), [])

    def test_incomplete_inline_does_not_become_a_definition(self):
        self.assertEqual(self.extract("[a](file"), [])

    def test_definition_in_lazy_quote(self):
        self.assertEqual(self.extract("> [a]:\n  doc.md\n\n[a]"), [(4, "doc.md")])

    def test_definition_does_not_start_new_quote(self):
        self.assertEqual(self.extract("[a]:\n> text\n\n[a]"), [])

    def test_unquoted_underline_cannot_end_quoted_paragraph(self):
        self.assertEqual(self.extract("> x\ny\n===\n[id]: a\n\n[id]"), [])
        self.assertEqual(self.extract("> x\n> ===\n[id]: a\n\n[id]"), [(5, "a")])

    def test_task_marker_does_not_use_a_shortcut_definition(self):
        for marker in ("- [x]", "* [X]", "> + [x]", "1. [X]", "2) [x]", "- [ ]"):
            with self.subTest(marker=marker):
                doc = marker + " [manual](guide.md) and [x] [x]\n\n[x]: todo.md"
                self.assertEqual(self.extract(doc), [(1, "guide.md"), (1, "todo.md"), (1, "todo.md")])
        self.assertEqual(self.extract("- [x]\n  - [X]\t[manual][x]\n\n[x]: a.md"), [(2, "a.md")])

    def test_task_like_links_still_resolve(self):
        text = ("- [x](direct.md)\n- [X][guide]\n- [x][]\n- [x].\n- Read\n  [x] next\n\n"
                "[x]: todo.md\n[guide]: guide.md")
        self.assertEqual(self.extract(text), [(1, "direct.md"), (2, "guide.md"), (3, "todo.md"),
                                              (4, "todo.md"), (6, "todo.md")])

    def test_numbered_task_needs_a_list_boundary(self):
        text = ("Paragraph\n2. [x] still prose\n\n1. [x] first\n2. [x] second\n"
                "   3. [x] still prose\n\n[x]: real.md")
        self.assertEqual(self.extract(text), [(2, "real.md"), (6, "real.md")])
        self.assertEqual(self.extract("Prose\n2. ~~~\n[visible](guide.md)"), [(3, "guide.md")])

    def test_empty_marker_does_not_interrupt(self):
        for marker in ("*", "+", "1."):
            with self.subTest(marker=marker):
                self.assertEqual(self.extract("a\n" + marker + "\n[id]: a\n\n[id]"), [])

    def test_empty_item_followed_by_blank(self):
        self.assertEqual(self.extract("-\n\n    [a](skip)"), [])
        self.assertEqual(self.extract("-\n    [a](real)"), [(2, "real")])

    def test_empty_marker_uses_default_width(self):
        self.assertEqual(self.extract("-   \n  x\n\n    [a](real)"), [(4, "real")])

    def test_html_dedent_in_nested_list(self):
        doc = "- outer\n  - inner\n    - deep\n    <details>\n    [x](hidden)\n    </details>"
        self.assertEqual(self.extract(doc), [])

    def test_fence_dedent_in_nested_list(self):
        doc = "- outer\n  - inner\n    - deep\n    - ~~~\n      [x](hidden)\n      ~~~"
        self.assertEqual(self.extract(doc), [])

    def test_raw_parser_resets_across_blocks(self):
        doc = '<div id="unfinished"\n*hello*\n\n- <img src="image.png">'
        self.assertEqual(self.extract(doc), [(4, "image.png")])

    def test_adjacent_unclosed_raw_block_swallows_tag(self):
        doc = '<div id="unfinished"\n*hello*\n\n<a href="actual">\n</a>'
        self.assertEqual(self.extract(doc), [])

    def test_quote_separates_raw_blocks(self):
        doc = '<div id="unfinished"\n*hello*\n\n> <a href="actual">'
        self.assertEqual(self.extract(doc), [(4, "actual")])

    def test_fence_separates_raw_blocks(self):
        doc = '<div id="unfinished"\n\n~~~\nhello\n~~~\n<a href="actual">'
        self.assertEqual(self.extract(doc), [(6, "actual")])


    def test_indented_quote_after_quoted_definition(self):
        self.assertEqual(self.extract("> [a]: a.md\n    > [x](test.md)"),
                         [(2, "test.md")])

    def test_deep_quote_after_definition(self):
        self.assertEqual(self.extract("> > [a]: a.md\n\t> > [x](test.md)"),
                         [(2, "test.md")])

    def test_blank_ends_quoted_definition(self):
        self.assertEqual(self.extract("> [a]: a.md\n\n    > [x](test.md)"), [])

    def test_unquoted_definition_then_indented_quote(self):
        self.assertEqual(self.extract("[a]: a.md\n    > [x](test.md)"), [])

    def test_indented_example_in_new_block(self):
        self.assertEqual(self.extract("> [a]: a.md\n    [x](test.md)"), [])


if __name__ == "__main__":
    unittest.main()
