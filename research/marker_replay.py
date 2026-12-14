"""Trace saved marker addresses through permutations with known topic identities."""
import argparse
from collections import Counter
from itertools import islice, permutations
import json
from math import factorial
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_git import git
from trace_section import trace


CASES = ("travels", "renamed", "left-behind", "rewritten", "identical", "removed")
BATCH = 840  # Each history also needs one baseline. Stay below the 1,000-commit limit.


def guide(order, case, *, base=False):
    lines = []
    for position, topic in enumerate(order):
        follows = case in ("travels", "renamed")
        marker = topic if follows else position
        title = "Install" if case == "renamed" and not base else "Setup"
        lines.append(f"# {title}")
        if base or case != "removed":
            lines.append(f'<a id="unit-{marker}"></a>')
        if case == "identical":
            lines.append("Power on the unit.")
        elif case == "rewritten" and not base:
            lines.append(f"Switch on machine {topic}.")
        else:
            lines.append(f"Start device {topic}.")
    return "\n".join(lines) + "\n"


def commits(repo, orders, case, fmt):
    subprocess.run(["git", "init", "--bare", "-q", "--template=", "--object-format=" + fmt, repo],
                   check=True)
    stream = bytearray()
    initial = tuple(range(len(orders[0])))
    for i, order in enumerate([initial] + orders):
        data = guide(order, case, base=i == 0).encode()
        stream.extend((f"commit refs/heads/history\n"
                       f"committer Tester <tester@example.invalid> {1700000000+i} +0000\n"
                       f"data 4\nstep\nM 100644 inline guide.md\ndata {len(data)}\n").encode())
        stream.extend(data + b"\n\n")
    git(repo, "fast-import", "--quiet", data=bytes(stream))
    return git(repo, "rev-list", "--reverse", "history").decode().splitlines()


def check(repo, ids, orders, case, topic):
    result = trace(repo, "guide.md", f"unit-{topic}", ids[0], ids[-1], limit=len(ids))
    assert result["commits_checked"] == len(orders) + 1
    assert result["address_kind"] == "marker"
    events = {row["commit"]: row for row in result["events"]}
    event = events[ids[0]]
    assert event["status"] == "same"
    first = None
    counts = Counter()
    for revision, order in zip(ids[1:], orders, strict=True):
        # A trace compresses adjacent equal blobs. Score every requested order.
        event = events.get(revision, event)
        position = order.index(topic)
        displaced = position != topic and case in ("left-behind", "rewritten", "identical")
        status = event["status"]
        if status != "same" and first is None:
            first = revision
        if status == "conflict":
            assert event["matched_anchor"] == f"unit-{position}"
            assert event["matched_line"] == 3 * position + 1
            assert event["landing_line"] == 3 * topic + 2
        if status == "same":
            landing = position if case in ("travels", "renamed") else topic
            assert event["landing_line"] == 3 * landing + 2
        assert (status == "unverified") == (case == "removed")
        counts.update(observations=1, displaced=int(displaced),
                      correct=int(displaced and status == "conflict"),
                      missed=int(displaced and status != "conflict"),
                      extra=int(not displaced and status == "conflict"),
                      unverified=int(status == "unverified"))
    assert result["first_change"] == first
    return counts


def run(size, fmt):
    rows = {}
    for case in CASES:
        counts = Counter()
        sequence = permutations(range(size))
        while orders := list(islice(sequence, BATCH)):
            with TemporaryDirectory() as temp:
                repo = Path(temp) / "example history.git"
                ids = commits(repo, orders, case, fmt)
                for topic in range(size):
                    counts.update(check(repo, ids, orders, case, topic))
        assert counts["observations"] == size * factorial(size)
        assert counts["displaced"] == counts["correct"] + counts["missed"]
        rows[case] = counts
        print(case, dict(counts), file=sys.stderr, flush=True)
    return dict(size=size, orders=factorial(size), scores=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, choices=range(2, 9), default=3)
    parser.add_argument("--object-format", choices=("sha1", "sha256"), default="sha1")
    args = parser.parse_args()
    print(json.dumps(run(args.size, args.object_format), indent=2, sort_keys=True))
