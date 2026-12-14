"""Check comparison rules and both experiment output conventions on small data."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
from unittest.mock import patch
import unittest

from research import recheck


class ReplayTests(unittest.TestCase):
    def test_application_digest_can_change_but_not_the_generator(self):
        original = dict(sha256={"check_links.py": "old", "experiment.py": "fixed"})
        updated = dict(sha256={"check_links.py": "new", "experiment.py": "fixed"})
        self.assertEqual(recheck.outcomes(original), recheck.outcomes(updated))
        updated["sha256"]["experiment.py"] = "different"
        self.assertNotEqual(recheck.outcomes(original), recheck.outcomes(updated))
        self.assertEqual(original["sha256"]["check_links.py"], "old")

    def test_every_saved_result_reports_a_change(self):
        for name, (baseline, *_) in recheck.STUDIES.items():
            with self.subTest(name=name):
                actual = json.loads((recheck.HERE / baseline).read_bytes())
                modified = dict(actual)
                modified["additional_result"] = 1
                self.assertNotEqual(recheck.outcomes(actual), recheck.outcomes(modified))

    def test_git_replays_use_the_recorded_grid_sizes(self):
        for name, arguments, baseline in (
                ("workflow", ["--width", "4"], "workflow-results.json"),
                ("staged", ["--width", "7", "--object-format", "sha1"], "staged-sha1.json"),
                ("markers", ["--size", "8"], "marker-results.json")):
            output = (recheck.HERE / baseline).read_bytes()
            result = subprocess.CompletedProcess([], 0, stdout=output)
            with self.subTest(name=name), patch.object(recheck.subprocess, "run", return_value=result) as run:
                with redirect_stdout(StringIO()):
                    self.assertTrue(recheck.replay(name))
                command = run.call_args.args[0]
                self.assertTrue(Path(command[1]).is_file())
                self.assertEqual(command[2:], arguments)

    def test_disabled_assertions_do_not_announce_a_match(self):
        import sys
        result = subprocess.run([sys.executable, "-O", recheck.__file__, "history"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("assertions", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_show_score_difference(self):
        data = json.loads((recheck.HERE / "history-results.json").read_bytes())
        data["statuses"]["moved"] += 1
        run = subprocess.CompletedProcess([], 0, stdout=json.dumps(data).encode())
        output = StringIO()
        with patch.object(recheck.subprocess, "run", return_value=run), redirect_stdout(output):
            self.assertFalse(recheck.replay("history"))
        self.assertIn('"moved": 101', output.getvalue())

    def test_output_file_stays_in_temporary_directory(self):
        written = []

        def run(command, **options):
            path = Path(command[2])
            self.assertNotEqual(path.parent, recheck.HERE)
            path.write_bytes((recheck.HERE / "review-final.json").read_bytes())
            written.append(path)
            return subprocess.CompletedProcess(command, 0, stdout=b"progress only")

        with patch.object(recheck.subprocess, "run", side_effect=run), redirect_stdout(StringIO()):
            self.assertTrue(recheck.replay("folders"))
        self.assertFalse(written[0].exists())
