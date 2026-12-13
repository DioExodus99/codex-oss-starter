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


if __name__ == "__main__":
    unittest.main()
