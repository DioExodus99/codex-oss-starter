"""Replay selected offline experiments and compare outcomes with archived results."""
import argparse
import difflib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
# '@' marks experiments that write their report to a filename instead of stdout.
STUDIES = {
    "workflow": ("workflow-results.json", "workflow_replay.py", "--width", "4"),
    "staged": ("staged-sha1.json", "staged_parity.py", "--width", "7", "--object-format", "sha1"),
    "markers": ("marker-results.json", "marker_replay.py", "--size", "8"),
    "history": ("history-results.json", "history_replay.py", "--cycles", "100"),
    "bookmarks": ("bookmark-results.json", "bookmark_test.py", "--size", "6"),
    "headings": ("heading-after.json", "heading_repairs.py", "--size", "4"),
    "collisions": ("collision-replay.json", "collision_test.py", "@", "--size", "4"),
    "edits": ("edited-moves.json", "edited_moves.py", "--size", "8"),
    "repairs": ("repair-final.json", "repair_test.py", "@", "--size", "5"),
    "folders": ("review-final.json", "review_matrix.py", "@", "--size", "5"),
}
APPLICATION = {"check_links.py", "compare_sections.py", "review_docs.py", "review_git.py",
               "trace_section.py"}


def outcomes(data):
    """Allow application source to evolve. Preserve generator digests and every score."""
    result = dict(data)
    if "checker" in result:
        result["checker"] = "<application>"
    for key in ("sha256", "hashes"):
        if key in result:
            result[key] = {name: "<application>" if name in APPLICATION or name + ".py" in APPLICATION
                           else digest for name, digest in result[key].items()}
    return json.dumps(result, indent=2, sort_keys=True).splitlines(keepends=True)


def replay(name):
    baseline, script, *args = STUDIES[name]
    expected = json.loads((HERE / baseline).read_text(encoding="utf-8"))
    with TemporaryDirectory() as temp:
        output = Path(temp) / "result.json"
        command = [sys.executable, str(HERE / script),
                   *(str(output) if arg == "@" else arg for arg in args)]
        process = subprocess.run(command, check=True, stdout=subprocess.PIPE)
        actual = json.loads(output.read_bytes() if "@" in args else process.stdout)
    delta = list(difflib.unified_diff(outcomes(expected), outcomes(actual),
                                      fromfile=baseline, tofile="current/" + script))
    if delta:
        sys.stdout.writelines(delta)
        return False
    print(f"{name} matched {baseline}", flush=True)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studies", nargs="+", choices=STUDIES,
                        help="start with history. The full staged, workflow and marker grids can take tens of minutes")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable Python assertions to verify the experiment controls")
    try:
        checks = [replay(name) for name in dict.fromkeys(args.studies)]
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
