import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from compare_sections import compare, index


class RetargetTests(unittest.TestCase):
    def changes(self, before, after):
        return [(m.old_anchor, m.new_anchor) for m in compare(index(before), index(after))]

    def test_swap(self):
        self.assertEqual(self.changes("## Run\nA\n## Run\nB", "## Run\nB\n## Run\nA"),
                         [("run", "run-1"), ("run-1", "run")])

    def test_swap_under_linked_headings_uses_visible_heading_text(self):
        before = "[ref]: guide.md\n\n## [Setup][ref]\nA\n## Setup\nB"
        after = "## Setup\nB\n## [Setup](docs(v2)/guide.md)\nA"
        self.assertEqual(self.changes(before, after),
                         [("setup", "setup-1"), ("setup-1", "setup")])

    def test_insertion(self):
        self.assertEqual(self.changes("# X\none", "# X\ntwo\n# X\none"), [("x", "x-1")])

    def test_same_body_twice(self):
        self.assertEqual(self.changes("# X\na\n# X\na", "# X\nb\n# X\na"), [])
        self.assertEqual(self.changes("# X\na", "# X\nb\n# X\na\n# X\na"), [])

    def test_edited(self):
        self.assertEqual(self.changes("# X\na", "# X\nb\n# X\na changed"), [])

    def test_blank(self):
        self.assertEqual(self.changes("# X\n\n# X", "# X\nB\n# X"), [])

    def test_removed_anchor(self):
        self.assertEqual(self.changes("# X\nA\n# X\nB", "# X\nB"), [])

    def test_underlined(self):
        self.assertEqual(self.changes("Run\n---\nA", "Run\n---\nB\n\nRun\n---\nA"),
                         [("run", "run-1")])

    def test_unique_names(self):
        self.assertEqual(self.changes("# A\na\n# B\nb", "# B\nb\n# A\na"), [])

    def test_normalization_collision(self):
        self.assertEqual(self.changes("# Run!\na\n# Run?\nb", "# Run?\nb\n# Run!\na"),
                         [("run", "run-1"), ("run-1", "run")])

    def test_read_only_cli(self):
        script = Path(__file__).resolve().with_name("compare_sections.py")
        with tempfile.TemporaryDirectory() as d:
            old, new = Path(d) / "old.md", Path(d) / "new.md"
            old.write_text("# Run\nPrivate details")
            new.write_text("# Run\nOther\n# Run\nPrivate details")
            result = subprocess.run([sys.executable, str(script), str(old), str(new), "--format", "json"],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn("Private details", result.stdout)
            self.assertEqual(json.loads(result.stdout)["possible_retargets"][0]["new_line"], 3)
            self.assertEqual(old.read_text(), "# Run\nPrivate details")
            self.assertEqual(new.read_text(), "# Run\nOther\n# Run\nPrivate details")

    def test_explicit_edited(self):
        old = '## Setup\n\n<a name="server"></a>\nOld'
        new = '## Setup\nOther\n## Setup\n<a id="server"></a>\nNew'
        move, = compare(index(old), index(new))
        self.assertEqual((move.old_anchor, move.new_anchor, move.stable_anchor),
                         ("setup", "setup-1", "server"))

    def test_duplicate_marker_suppresses(self):
        old = '# Setup\n<a name="item"></a>\nA'
        new = '# Setup\n<a name="item"></a>\nB\n# Setup\n<a name="item"></a>\nA'
        self.assertEqual(self.changes(old, new), [])

    def test_heading_marker_collision(self):
        old = '# Setup\n<a name="setup"></a>\nA'
        new = '# Setup\nB\n# Setup\n<a name="setup"></a>\nA'
        self.assertEqual(self.changes(old, new), [])

    def test_marker_removed(self):
        old = '# Setup\n<a name="old"></a>\nA'
        new = '# Setup\nB\n# Setup\n<a name="new"></a>\nA'
        self.assertEqual(self.changes(old, new), [])

    def test_code_sample_is_not_a_marker(self):
        old = '# A\n~~~\n<a name="one"></a>\n~~~\nx'
        new = '# A\ny\n# A\n~~~\n<a name="one"></a>\n~~~\nz'
        self.assertEqual(self.changes(old, new), [])


    def test_partial_line_duplicate_forbids_suggestion(self):
        old = '# Setup\n<a name="server"></a>\nOld'
        new = '# Setup\nSee <a id="server"></a> copy\n# Setup\n<a name="server"></a>\nNew'
        self.assertEqual(list(compare(index(old), index(new))), [])

    def test_fenced_example_does_not_hide_suggestion(self):
        old = '# Setup\n<a name="server"></a>\nOld'
        new = '# Setup\n~~~\n<a name="server"></a>\n~~~\n# Setup\n<a name="server"></a>\nNew'
        self.assertEqual(len(list(compare(index(old), index(new)))), 1)

    def test_ambiguous_generated_anchor_is_not_suggested(self):
        old = '# Setup\nA'
        new = '# Setup\n<a id="setup-1"></a>\nB\n# Setup\nA'
        self.assertEqual(list(compare(index(old), index(new))), [])


if __name__ == "__main__":
    unittest.main()
