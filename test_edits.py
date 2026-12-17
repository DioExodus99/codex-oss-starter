"""Checks for the opt-in edited section comparison."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from compare_sections import compare, index
from review_docs import review


A = "Run the local server."
B = "Check the server logs."
C = "Confirm the server status."
D = "Launch the web client."
E = "Review the client history."


def section(*lines, title="Setup"):
    return f"## {title}\n" + "\n".join(lines) + "\n"


def moves(old, new):
    return list(compare(index(old), index(new), follow_edits=True))


class EditedTests(unittest.TestCase):
    def test_edit_still_requires_opt_in(self):
        old = section(A, B, C)
        new = section(D, E) + section(A, "Edited.", C)
        self.assertEqual(list(compare(index(old), index(new))), [])
        m, = moves(old, new)
        self.assertEqual((m.old_anchor, m.new_anchor, m.matched_lines), ("setup", "setup-1", 2))

    def test_exact_match_has_priority(self):
        old = section(A, B, C)
        new = section(D, E) + old
        m, = moves(old, new)
        self.assertEqual(m.matched_lines, 0)

    def test_edit_without_move(self):
        self.assertFalse(moves(section(A, B), section(A, B, "new")))

    def test_insert_or_delete(self):
        for old, new in ((section(A, B), section(A, B, C)), (section(A, B, C), section(A, B))):
            m, = moves(old, section(D) + new)
            self.assertEqual(m.matched_lines, 2)

    def test_ignore_blank_lines_and_indent(self):
        m, = moves(section(A, B), section(D) + section(" " + A, "", B))
        self.assertEqual(m.matched_lines, 2)

    def test_refuse_single_line(self):
        self.assertFalse(moves(section(A, B), section(D) + section(A, "new")))

    def test_unicode_separator_does_not_count_as_two_matching_lines(self):
        one_line = A + "\u2028" + B
        self.assertFalse(moves(section(one_line), section(D) + section(one_line, "new")))

    def test_short_or_symbol_only_lines_are_weak(self):
        for weak in ("Setup", "***************", "a b c d e f g h i j k"):
            self.assertFalse(moves(section(A, weak), section(D) + section(A, weak, "new")))

    def test_ignore_repeated_lines(self):
        self.assertFalse(moves(section(A, A, B), section(D) + section(A, B, "new")))
        self.assertFalse(moves(section(A, B), section(D, B) + section(A, B, "new")))

    def test_majority_must_hold_in_both_directions(self):
        self.assertFalse(moves(section(A, B), section(D) + section(A, B, C, E)))
        self.assertFalse(moves(section(A, B, C, E), section(D) + section(A, B)))

    def test_reordered_lines_are_ambiguous(self):
        self.assertFalse(moves(section(A, B, C), section(D) + section(B, A, C)))

    def test_split_and_merge(self):
        self.assertFalse(moves(section(A, B, C), section(C) + section(A, B)))
        self.assertFalse(moves(section(A, B) + section(C), section(D) + section(A, B, C)))

    def test_heading_scope(self):
        self.assertFalse(moves(section(A, B), section(D) + section(A, B, C, title="Unrelated")))
        m, = moves(section(A, B), section(D) + section(A, B, C, title="Setup!"))
        self.assertEqual(m.new_anchor, "setup-1")

    def test_ambiguous_anchor(self):
        self.assertFalse(moves(section(A, B), section('<a id="setup-1"></a>') + section(A, B, C)))

    def test_no_fallback_when_marker_changes(self):
        original = section('<a id="one"></a>', A, B)
        revised = section(D) + section('<a id="two"></a>', A, B)
        self.assertFalse(moves(original, revised))

    def test_unicode(self):
        a = "ローカルサーバーを起動します"
        b = "サーバーのログを確認します"
        m, = moves(section(a, b), section(D) + section(a, b, "変更"))
        self.assertEqual(m.matched_lines, 2)


class EditReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old, self.new = [Path(tmp.name) / name for name in ("old", "new")]
        for folder in (self.old, self.new):
            folder.mkdir()
            (folder / "links.md").write_text("[Server](guide.md#setup)\n[Client](guide.md#setup-1)")
        (self.old / "guide.md").write_text(section(A, B) + section(D, E))
        (self.new / "guide.md").write_text(section(D, E, "updated") + section(A, B, "edited"))

    def test_explains_and_omits_prose(self):
        report = review(self.old, self.new, follow_edits=True)
        self.assertEqual(len(report["possible_retargets"]), 2)
        self.assertEqual(report["possible_retargets"][0]["evidence"],
                         dict(before_line=1, landing_line=1, matched_line=5,
                              match="unchanged_lines", matched_lines=2))
        self.assertNotIn(A, json.dumps(report))
        self.assertNotIn(E, json.dumps(report))

    def test_repaired_links(self):
        (self.new / "links.md").write_text("[Client](guide.md#setup)\n[Server](guide.md#setup-1)")
        self.assertEqual(review(self.old, self.new, follow_edits=True)["possible_retargets"], [])

    def test_partly_repaired(self):
        (self.new / "links.md").write_text("[Server](guide.md#setup-1)\n[Client](guide.md#setup-1)")
        alert, = review(self.old, self.new, follow_edits=True)["possible_retargets"]
        self.assertEqual((alert["line"], alert["suggested_anchor"]), (2, "setup"))

    def test_file_cli(self):
        script = Path(__file__).with_name("compare_sections.py")
        result = subprocess.run([sys.executable, script, self.old / "guide.md", self.new / "guide.md",
                                 "--follow-edits", "--format", "json"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["possible_retargets"][0]["matched_lines"], 2)
        self.assertNotIn(A, result.stdout)

    def test_folder_cli(self):
        script = Path(__file__).with_name("review_docs.py")
        result = subprocess.run([sys.executable, script, self.old, self.new, "--follow-edits",
                                 "--fail-on", "new", "--format", "markdown"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2 unchanged lines", result.stdout)
        self.assertNotIn(A, result.stdout)


if __name__ == "__main__":
    unittest.main()
