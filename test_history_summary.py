"""Known review intervals and exact per-commit counts."""
from itertools import product
import json
import shutil
import unittest

from research.history_replay import fixture
import test_trace
from trace_section import format_summary, summarize, trace


class IntervalTests(unittest.TestCase):
    def test_all_short_status_sequences(self):
        ids = list("abcdefg")
        for tail in product(("same", "moved", "unverified", "unavailable"), repeat=6):
            statuses = ("same",) + tail
            events = [dict(commit=oid, status=statuses[i]) for i, oid in enumerate(ids)
                      if i == 0 or statuses[i-1] != statuses[i]]
            summary = summarize(ids, events)
            self.assertEqual(summary["final_status"], statuses[-1])
            flagged = [oid for oid, status in zip(ids, statuses) if status != "same"]
            self.assertEqual(summary["review_commits"], len(flagged))
            self.assertEqual(sum(summary["statuses"].values()), len(ids))
            covered = []
            for group in summary["intervals"]:
                i, j = ids.index(group["first"]), ids.index(group["last"])
                covered.extend(ids[i:j+1])
                self.assertEqual(statuses[i-1], "same")
                if j+1 < len(ids):
                    self.assertEqual(statuses[j+1], "same")
                self.assertEqual(group["next_same"], ids[j+1] if j+1 < len(ids) else None)
                self.assertEqual(group["commits"], j-i+1)
                self.assertEqual(group["statuses"], {s: statuses[i:j+1].count(s)
                                                     for s in set(statuses[i:j+1])})
            self.assertEqual(covered, flagged)

    def test_markdown_output_keeps_unusual_paths_in_one_fence(self):
        result = dict(document="g\n```\r\n## Wrong\u202e.md", anchor="setup",
                      commits_checked=1, summary=dict(review_commits=0, intervals=[], final_status="same"))
        text = format_summary(result, markdown=True)
        self.assertEqual(text.count("```"), 2)
        self.assertNotIn("\n## Wrong", text)
        self.assertNotIn("\u202e", text)
        self.assertNotIn("| First", text)


@unittest.skipUnless(shutil.which("git"), "Git required")
class HistorySummaryTests(unittest.TestCase):
    setUp = test_trace.TraceTests.setUp
    run_git = test_trace.TraceTests.run_git
    save = test_trace.TraceTests.save
    write = test_trace.TraceTests.write
    change = test_trace.TraceTests.change
    cli = test_trace.TraceTests.cli

    def test_open_interval_and_unchanged_commits(self):
        moved = self.change("# Setup\nClient\n# Setup\nServer")
        self.write("unrelated", "change")
        last = self.save()
        result = self.cli("guide.md", "setup", self.first, "--format", "markdown")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"| {moved[:12]} | {last[:12]} | 2 | moved (2) | Open at head |", result.stdout)
        self.assertNotIn("Server", result.stdout)

    def test_json_preserves_events_and_exact_limits(self):
        changed = self.change("# Setup\nRewritten text")
        recovered = self.change("# Setup\nServer")
        self.change("# Setup\nLater edit")
        args = ["guide.md", "setup", self.first, recovered, "--format", "json"]
        plain = json.loads(self.cli(*args).stdout)
        result = self.cli(*args, "--summary")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        info = report.pop("summary")
        self.assertEqual(report, plain)
        self.assertEqual(info["statuses"], {"same": 2, "unverified": 1})
        self.assertEqual(info["intervals"], [dict(first=changed, last=changed,
                         next_same=recovered, commits=1, statuses={"unverified": 1})])

    def test_first_and_last_groups_retained(self):
        root = self.root.parent / "ranges.git"
        ids = fixture(root, 1000)
        result = trace(root, "guide.md", "setup", ids[0], ids[-1], limit=1000, summary=True)
        self.assertEqual(len(result["summary"]["intervals"]), 200)
        self.assertEqual(result["summary"]["review_commits"], 500)
        text = format_summary(result, markdown=True)
        self.assertEqual(text.count("\n| "), 52)
        self.assertIn(ids[2][:12], text)
        self.assertIn(ids[997][:12], text)
        self.assertNotIn(ids[502][:12], text)
        self.assertIn("for all 200", text)

    def test_clean_range(self):
        result = self.cli("guide.md", "setup", "HEAD", "--summary")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Commits to review: 0", result.stdout)
        self.assertNotIn("Open at head", result.stdout)
