"""Trace overlapping ranges of a synthetic history, checking every event."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_git import git
from trace_section import trace


DOCUMENT = "docs/Café [1]* 100%.md"
STEPS = ("original", "executable", "swap", "swap", "rewrite", "rename",
         "delete", "symlink", "directory", "swap", "duplicate", "original")
BASES = {"original", "executable", "swap"}


def fixture(repo, cycles, identity, fmt):
    subprocess.run(["git", "init", "-q", "--bare", "--template=", "--object-format=" + fmt, repo],
                   check=True)
    stream = bytearray()

    def put(path, text, mode="100644"):
        content = text.encode("utf-8")
        stream.extend(f"M {mode} inline {path}\ndata {len(content)}\n".encode() + content + b"\n")

    def block(topic, title="Setup", suffix=""):
        marker = f'<a id="{topic}"></a>\n' if identity == "marker" else ""
        return f"# {title}\n{marker}Start {topic}{suffix}.\n"

    server, client = block("server"), block("client")
    versions = dict(original=server + client, executable=server + client,
                    swap=client + server, duplicate=server + server,
                    rewrite=block("server", suffix=" now") + block("client", suffix=" now"),
                    rename=block("server", "Install") + block("client", "Connect"))
    for i, step in enumerate(STEPS * cycles):
        stream.extend((f"commit refs/heads/history\n"
                       f"committer Example <example@example.invalid> {1700000000+i} +0000\n"
                       f"data 5\nstep\n").encode())
        # A matching glob and an unrelated counter change on every commit.
        put("docs/Café 1X 100%.md", str(i))
        put("counter.txt", str(i))
        if i:
            stream.extend(f"D {DOCUMENT}\n".encode())
        if step == "directory":
            put(DOCUMENT + "/nested.md", client)
        elif step == "symlink":
            put(DOCUMENT, "Café 1X 100%.md", "120000")
        elif step != "delete":
            put(DOCUMENT, versions[step], "100755" if step == "executable" else "100644")
        stream.extend(b"\n")
    git(repo, "fast-import", "--quiet", data=bytes(stream))
    return git(repo, "rev-list", "--reverse", "history").decode().splitlines()


def expected_events(ids, steps, identity):
    """Derive expected events from topic order, independent of Markdown parsing."""
    client = steps[0] == "swap"
    second = 4 if identity == "marker" else 3
    events = []
    previous = None
    for oid, step in zip(ids, steps):
        state = {"delete": "absent", "directory": "absent", "symlink": "absent",
                 "executable": "original"}.get(step, step)
        if previous == state:
            continue
        previous = state
        event = dict(commit=oid)
        if state == "absent":
            event.update(status="unavailable")
        elif state == "duplicate" or (identity == "body" and state in ("rewrite", "rename")):
            event.update(status="unverified", landing_line=None if state == "rename" else 1)
        elif state == "rename":
            event.update(status="unresolved", landing_line=None,
                         matched_anchor="connect" if client else "install",
                         matched_line=second if client else 1)
        else:
            moved = (state == "swap") != client
            event.update(status="moved" if moved else "same", landing_line=1,
                         matched_anchor="setup-1" if moved else "setup",
                         matched_line=second if moved else 1)
        events.append(event)
    return events


def measure(repo, ids, cycles, identity, fmt):
    statuses = Counter()
    calls = Counter()
    digest = sha256()
    steps = STEPS * cycles
    windows = visits = 0
    original_run = subprocess.run

    def count(command, **kwargs):
        calls[command[4]] += 1
        return original_run(command, **kwargs)

    if len(ids) != len(steps):
        raise RuntimeError("Incomplete fixture")
    with patch.object(subprocess, "run", count):
        for start, step in enumerate(steps):
            if step not in BASES:
                continue
            for stop in range(start + 1, len(ids) + 1):
                window = ids[start:stop]
                report = trace(repo, DOCUMENT, "#setup", window[0], window[-1], limit=len(window))
                events = expected_events(window, steps[start:stop], identity)
                first = next((e["commit"] for e in events if e["status"] != "same"), None)
                if (report["events"] != events or report["first_change"] != first
                        or report["commits_checked"] != len(window)):
                    raise RuntimeError(f"Unexpected trace at {start}:{stop}: {report['events'][:8]}")
                statuses.update(event["status"] for event in events)
                digest.update(json.dumps(report, sort_keys=True).encode() + b"\n")
                windows += 1
                visits += len(window)
            if start % len(STEPS) == 0:
                print(f"{identity} {fmt} {windows} windows", file=sys.stderr, flush=True)
    return dict(commits=len(ids), windows=windows, visits=visits, identity=identity,
                object_format=fmt, statuses=statuses, calls=calls, reports_sha256=digest.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, choices=range(1, 11), default=1)
    parser.add_argument("--object-format", choices=("sha1", "sha256"), default="sha1")
    parser.add_argument("--identity", choices=("body", "marker"), default="body")
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "test history.git"
        history = fixture(path, args.cycles, args.identity, args.object_format)
        result = measure(path, history, args.cycles, args.identity, args.object_format)
    print(json.dumps(result, sort_keys=True, indent=2))
