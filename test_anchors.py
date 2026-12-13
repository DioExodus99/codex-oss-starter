import tempfile
import unittest
from pathlib import Path

from check_links import anchor_ids, scan, sections


class Anchors(unittest.TestCase):
    def ids(self, text):
        return anchor_ids(text.splitlines())

    def test_collision(self):
        lines = "# A\n# A-1\n# A\n# A\n# A-1".splitlines()
        self.assertEqual([s.anchor for s in sections(lines)], ["a", "a-1", "a-2", "a-3", "a-1-1"])

    def test_formatting(self):
        self.assertEqual(self.ids("## **Quick**  `start` _now_! ##\n# API_v2"),
                         {"quick--start-now", "api_v2"})

    def test_underlined(self):
        self.assertEqual(self.ids("An example\n===========\n\nSecond\nline\n---"),
                         {"an-example", "second-line"})

    def test_ignore_code_and_comments(self):
        text = '~~~\n# Hidden\n<a name="gone">\n~~~\n<!-- <a id="no"> -->\n`<a id="hidden">`'
        self.assertEqual(self.ids(text), set())

    def test_custom(self):
        self.assertEqual(self.ids('<a name="ID"></a>\n\n<a id="Case"></a>'), {"ID", "Case"})

    def test_local(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.md").write_text("# Intro\n[x](#intro)\n[y](#removed)")
            self.assertEqual(scan(root)[1], [])
            problems = scan(root, anchors=True)[1]
            self.assertEqual(problems, [("a.md", 3, "missing anchor", "#removed")])

    def test_cross_document(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "d.md").write_text("# Café\n# Café", encoding="utf-8")
            (root / "a.md").write_text("[x](d.md#caf%C3%A9-1)\n[y](d.md#caf%C3%A9-2)")
            problems = scan(root, anchors=True)[1]
            self.assertEqual(problems, [("a.md", 2, "missing anchor", "d.md#caf%C3%A9-2")])

    def test_do_not_check_external_or_binary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "d.png").write_bytes(b"\xff")
            (root / "a.md").write_text("[x](https://example.org/doc.md#no) [y](d.png#id)")
            self.assertEqual(scan(root, anchors=True)[1], [])

    def test_outside_not_read(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "a.md").write_text("[x](../outside.md#h)")
            self.assertEqual(scan(root, anchors=True)[1][0].reason, "outside root")


    def check_fragment(self, text, name="server"):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "target.md").write_text(text, encoding="utf-8")
            (root / "index.md").write_text(f"[Read](target.md#{name})", encoding="utf-8")
            self.assertEqual(scan(root)[1], [])
            return [f.reason for f in scan(root, anchors=True)[1]]

    def test_same_heading_and_marker(self):
        self.assertEqual(self.check_fragment('# Server\n\n<a name="server"></a>'),
                         ["ambiguous anchor"])

    def test_duplicate_in_one_html_block(self):
        text = '<div>\n<a name="server"></a>\n<a id="server"></a>\n</div>'
        self.assertEqual(self.check_fragment(text), ["ambiguous anchor"])

    def test_same_name_and_id_one_element(self):
        self.assertEqual(self.check_fragment('<a name="server" id="server"></a>'), [])

    def test_example_does_not_duplicate(self):
        text = '<a id="server"></a>\n\n~~~html\n<a id="server"></a>\n~~~'
        self.assertEqual(self.check_fragment(text), [])

    def test_duplicate_only_when_referenced(self):
        text = '# Server\n\n<a name="server"></a>\n\n# Client'
        self.assertEqual(self.check_fragment(text, "client"), [])

    def test_duplicate_percent_encoded_target(self):
        text = '<a id="server"></a> and <a id="serv&#101;r"></a>'
        self.assertEqual(self.check_fragment(text, "s%65rver"), ["ambiguous anchor"])

    def test_distinct_case(self):
        self.assertEqual(self.check_fragment('<a name="Server"></a> and <a id="server"></a>'), [])


if __name__ == "__main__":
    unittest.main()
