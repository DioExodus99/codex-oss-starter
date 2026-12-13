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


if __name__ == "__main__":
    unittest.main()
