"""Compare staged reviews and local action runs against known synthetic edits."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_action import run
from review_docs import markdown_report
from review_git import review_commits


SERVER = "# Setup\nStart the server locally.\nOpen the server logs.\n"
CLIENT = "# Setup\nConnect the client.\n"
MARKED = '# Setup\n<a id="server"></a>\nStart server.\n# Setup\n<a id="client"></a>\nConnect client.\n'
SWAP = '# Setup\n<a id="server"></a>\nConnect client.\n# Setup\n<a id="client"></a>\nStart server.\n'
GUIDE = "# Start\nRead this first."
SAVED = "topics.md#server\nold.md#start\n"
FILES = {
    "index.md": ("[Server](topics.md#server) [Read](old.md#start) "
                 "[Install](guide.md#setup) ![Icon](icon.png) [Old](lost.md)",) * 4,
    "topics.md": (MARKED, SWAP, SWAP.replace("Start server.", "Run daemon."), None),
    "old.md": (GUIDE, None, None, None),
    "new café #1.md": (None, GUIDE, GUIDE + " Updated.", GUIDE),
    "copy.md": (None, None, None, GUIDE),
    "guide.md": (SERVER + CLIENT, CLIENT + SERVER, CLIENT + SERVER + "More.\n", None),
    "icon.png": ("icon", None, "", None),
    "lost.md": (None, None, "Recovered", "Recovered"),
}


def fixture(folder, fmt):
    root = folder / "local checkout"
    root.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="Example", GIT_AUTHOR_EMAIL="tester@example.invalid",
               GIT_COMMITTER_NAME="Example", GIT_COMMITTER_EMAIL="tester@example.invalid")

    def git(*args, data=None):
        return subprocess.run(["git", "-C", root, *args], env=env, check=True,
                              input=data, capture_output=True).stdout.strip().decode("ascii")

    git("init", "-q", "--template=", "--object-format=" + fmt)
    git("config", "gc.auto", "0")
    zero = "0" * (40 if fmt == "sha1" else 64)
    entries = {}
    for name, variants in FILES.items():
        rows = []
        for text in variants:
            if text is None:
                mode, oid = "0", zero
            else:
                mode, oid = "100644", git("hash-object", "-w", "--stdin", data=text.encode())
            rows.append(f"{mode} {oid}\t{name}\0".encode())
        entries[name] = rows
        (root / name).write_text("[Dirty](unstaged.md)", encoding="utf-8")

    def stage(marker, move, guide, assets):
        states = (0, marker, move, move, move, guide, assets, assets)
        data = b"".join(rows[state] for rows, state in zip(entries.values(), states, strict=True))
        git("update-index", "-z", "--index-info", data=data)
        return git("write-tree")

    start = git("commit-tree", stage(0, 0, 0, 0), "-m", "Common base")
    git("update-ref", "HEAD", start)
    advanced = git("commit-tree", stage(0, 0, 0, 2), "-p", start, "-m", "Base fixes lost.md")

    def candidate(*states):
        return git("commit-tree", stage(*states), "-p", start, "-m", "Proposal")

    return root, start, advanced, candidate


def exercise(folder, fmt, width):
    root, start, advanced, candidate = fixture(folder, fmt)
    saved = folder / "saved.txt"
    saved.write_text(SAVED, encoding="utf-8")
    summary, output = folder / "job summary", folder / "step output"
    index = root / ".git" / "index"
    totals = Counter()
    for marker, move, guide, assets in product(range(width), repeat=4):
        head = candidate(marker, move, guide, assets)
        original = index.read_bytes()
        for check, rename, edits, bookmarks in product((False, True), repeat=4):
            copies = 1 + int(bookmarks)
            problems = copies * ((marker == 3) + (move != 0)) + (guide == 3) + assets % 2
            conflicts = copies * int(check and marker == 1)
            hints = copies * int(rename and move == 1)
            warnings = conflicts + int(guide == 1 or (guide == 2 and edits))
            cleared = int(assets >= 2)
            report = review_commits(root, "HEAD", staged=True, explain=True, check_markers=check,
                                    find_renames=rename, follow_edits=edits,
                                    bookmarks=saved if bookmarks else None)
            assert len(report["introduced"]) == problems
            assert len(report["possible_retargets"]) == warnings
            assert report["no_longer_reported"] == cleared
            targets = [f["suggested_target"] for f in report["introduced"] if "suggested_target" in f]
            assert targets == ["new%20caf%C3%A9%20%231.md#start"] * hints
            assert sum(f["evidence"]["match"] == "marker_conflict"
                       for f in report["possible_retargets"]) == conflicts
            assert report["base_commit"] == start and report.pop("head_kind") == "index"
            report["head_commit"] = head
            expected = markdown_report(report) + "\n"
            assert "unstaged.md" not in expected
            counts = f"new_problems={problems}\npossible_moves={warnings}\ncleared={cleared}\n"
            totals.update(staged=1, conflicts=conflicts, rename_hints=hints, problems=problems,
                          possible_moves=warnings, cleared=cleared)
            for policy in ("all", "new", "never"):
                summary.write_text("", encoding="utf-8")
                output.write_text("", encoding="utf-8")
                log = StringIO()
                with redirect_stdout(log):
                    code = run(dict(GITHUB_WORKSPACE=root, GITHUB_OUTPUT=output,
                                    GITHUB_STEP_SUMMARY=summary, DOC_REVIEW_BASE=advanced,
                                    DOC_REVIEW_HEAD=head, DOC_REVIEW_POLICY=policy,
                                    DOC_REVIEW_EDITS=str(edits), DOC_REVIEW_MARKERS=str(check),
                                    DOC_REVIEW_RENAMES=str(rename),
                                    DOC_REVIEW_BOOKMARKS=SAVED if bookmarks else ""))
                assert code == int(bool((policy != "never" and problems) or (policy == "all" and warnings)))
                assert summary.read_text(encoding="utf-8") == expected
                assert output.read_text(encoding="utf-8") == counts
                assert log.getvalue() == counts.strip().replace("\n", " ") + "\n"
                totals.update(actions=1)
                totals[policy + "_failures"] += code
            assert index.read_bytes() == original
        if totals["staged"] % 256 == 0:
            print(totals["staged"], file=sys.stderr, flush=True)
    return dict(width=width, scores=totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, choices=range(1, 5), default=1)
    parser.add_argument("--object-format", choices=("sha1", "sha256"), default="sha1")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions for this replay")
    with TemporaryDirectory() as temp:
        print(json.dumps(exercise(Path(temp), args.object_format, args.width), indent=2, sort_keys=True))
