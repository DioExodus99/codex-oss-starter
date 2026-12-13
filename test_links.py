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

    def test_missing(self):
        self.assertEqual(self.scan("Title\n![graph](fig.png)"),
                         ["docs/guide.md:2: missing: fig.png"])

    def test_local(self):
        (self.root / "a b.txt").touch()
        self.assertEqual(self.scan("[a](../a%20b.txt#section) [b](</a b.txt>)"), [])

    def test_external_and_anchor(self):
        self.assertEqual(self.scan("[x](https://example.org) [y](#part)"), [])

    def test_examples(self):
        self.assertEqual(self.scan("`[a](x)`\n~~~py\n[b](x)\n~~~"), [])

    def test_escape(self):
        self.assertIn("outside root", self.scan("[x](../../outside)")[0])

    def test_multiple(self):
        self.assertEqual(len(self.scan("[one](x) [two](y)")), 2)


class ParserTests(unittest.TestCase):
    def extract(self, doc):
        from check_links import targets
        return list(targets(doc.splitlines()))

    def test_gap(self):
        self.assertEqual(self.extract("[a]`x`(gone.md)"), [])
        self.assertEqual(self.extract("[a](gone.md)`x`"), [(1, "gone.md")])

    def test_code_and_unmatched_delimiters(self):
        self.assertEqual(self.extract("``[a](x)`` ` [b](y)"), [(1, "y")])

    def test_quoted_fence(self):
        self.assertEqual(self.extract("> ~~~\n> [a](x)\n> ~~~\n[b](y)"), [(4, "y")])

    def test_indented_example(self):
        self.assertEqual(self.extract("    [a](x)\n\n[b](y)"), [(3, "y")])

    def test_balanced(self):
        self.assertEqual(self.extract("![a [b]](x(y(z)).png 't')"), [(1, "x(y(z)).png")])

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


if __name__ == "__main__":
    unittest.main()
