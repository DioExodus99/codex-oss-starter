"""Create a temporary Git repository and trace a bookmark that has recovered by HEAD."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_git import git, review_commits
from trace_section import trace


ORIGINAL = "## Setup\nServer instructions.\n## Setup\nClient instructions.\n"
SWAPPED = "## Setup\nClient instructions.\n## Setup\nServer instructions.\n"
EDITED = "## Setup\nServer instructions with edits.\n## Setup\nClient instructions.\n"


def fixture(repo, size):
    # Every ten revisions form one cycle. Steps without a guide edit still
    # change a separate file to distinguish them from a missing commit.
    subprocess.run(["git", "init", "--bare", "-q", str(repo)], check=True)
    stream = bytearray()
    for i in range(size):
        stream.extend((f"commit refs/heads/history\n"
                       f"committer Fixture <fixture@example.invalid> {1700000000 + i} +0000\n"
                       f"data 5\nstep\nM 100644 inline counter.txt\ndata {len(str(i))}\n{i}\n").encode())
        if i == 0:
            link = b"[Server](guide.md#setup)\n"
            stream.extend(f"M 100644 inline index.md\ndata {len(link)}\n".encode() + link)
        step = i % 10
        if step == 7:
            stream.extend(b"D guide.md\n")
        elif step in (0, 2, 4, 6, 8):
            body = {2: SWAPPED, 4: EDITED}.get(step, ORIGINAL).encode()
            stream.extend(f"M 100644 inline guide.md\ndata {len(body)}\n".encode() + body)
        stream.extend(b"\n")
    git(repo, "fast-import", "--quiet", data=bytes(stream))
    return git(repo, "rev-list", "--reverse", "history").decode().splitlines()


def run(cycles):
    size = cycles * 10
    with TemporaryDirectory() as folder:
        repo = Path(folder) / "history.git"
        ids = fixture(repo, size)
        assert len(ids) == size
        start, end = ids[0], ids[-1]
        endpoints = review_commits(repo, start, end)
        assert endpoints["introduced"] == endpoints["possible_retargets"] == []
        report = trace(repo, "guide.md", "setup", start, end, limit=size)
        expected = [(ids[0], "same")]
        for n in range(0, size, 10):
            expected.extend([(ids[n + 2], "moved"), (ids[n + 4], "unverified"),
                             (ids[n + 6], "same"), (ids[n + 7], "unavailable"),
                             (ids[n + 8], "same")])
        events = report["events"]
        assert [(row["commit"], row["status"]) for row in events] == expected
        assert report["first_change"] == ids[2]
        assert report["commits_checked"] == size
        assert all(row["matched_anchor"] == "setup-1" for row in events if row["status"] == "moved")
        assert all(row["matched_anchor"] == "setup" for row in events if row["status"] == "same")
        assert events[-1]["status"] == "same"
        try:
            trace(repo, "guide.md", "setup", start, end, limit=size - 1)
        except ValueError as exc:
            assert "first-parent" in str(exc)
        else:
            raise AssertionError("An incomplete range must not pass")
    root = Path(__file__).resolve().parents[1]
    files = [root / name for name in ("check_links.py", "compare_sections.py", "review_docs.py",
                                      "review_git.py", "trace_section.py")] + [Path(__file__)]
    return dict(sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                commits=size, cycles=cycles, endpoint_alerts=0, first_flagged_position=3,
                events=len(events), statuses=Counter(row["status"] for row in events),
                incomplete_range_rejected=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=1, help="1 to 100 ten-commit cycles")
    args = parser.parse_args()
    if not 1 <= args.cycles <= 100:
        parser.error("Choose 1 to 100 cycles")
    print(json.dumps(run(args.cycles), sort_keys=True, indent=2))
