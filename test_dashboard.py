"""Offline report generation, escaping and CLI compatibility."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from build_tool import bundle
from check_links import Finding
from dashboard import render, scan_report
import json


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

    def test_demo_from_archive(self):
        self.run_report(0, "--demo", archive=True)
        page = self.out.read_text(encoding="utf-8")
        self.assertIn("Synthetic demo", page)
        self.assertEqual(page.count("<details "), 5)
        self.assertIn("ambiguous anchor", page)
        self.assertNotIn(str(self.root), page)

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

    def test_map_is_opt_in_on_clean_project(self):
        (self.root / "private-name.md").touch()
        self.run_report(0, ".")
        self.assertNotIn("private-name.md", self.out.read_text(encoding="utf-8"))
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
