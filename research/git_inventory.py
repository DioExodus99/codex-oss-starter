"""Measure temporary regular files for Git reviews with many unrelated assets."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_git


def fixture(repo, size):
    subprocess.run(["git", "init", "--bare", "--template=", "--object-format=sha1", "-q", repo],
                   check=True)
    stream = bytearray(b"blob\nmark :1\ndata 3\npng\n")

    def commit(i):
        stream.extend((f"commit refs/heads/docs\n"
                       f"committer Example <example@example.invalid> {1700000000+i} +0000\n"
                       f"data 4\ncase\n").encode())

    def put(path, data):
        stream.extend(f"M 100644 inline {path}\ndata {len(data)}\n".encode() + data + b"\n")

    commit(0)
    for n in range(size):
        stream.extend(f"M 100644 :1 assets/set-{n//100}/figure {n}.png\n".encode())
    put("leaf/only/sub/pixel.png", b"data")
    put("guide.md", b"# Setup\nServer\n# Setup\nClient\n")
    put("index.md", (f"![first](assets/set-0/figure%200.png)\n"
                     f"![last](/assets/set-{(size-1)//100}/figure%20{size-1}.png)\n"
                     "[folder](leaf/only/)\n"
                     "[server](guide.md#setup)\n"
                     "[already missing](assets/set-0/absent.png)\n").encode())
    stream.extend(b"\n")
    commit(1)
    put("unrelated.bin", b"update")
    stream.extend(b"\n")
    commit(2)
    stream.extend(b"D assets/set-0/figure 0.png\nD leaf/only/sub/pixel.png\n")
    put("guide.md", b"# Setup\nClient\n# Setup\nServer\n")
    stream.extend(b"\n")
    commit(3)
    stream.extend(b"M 100644 :1 assets/set-0/figure 0.png\nM 100644 :1 leaf/only/sub/new.png\n\n")
    review_git.git(repo, "fast-import", "--quiet", data=bytes(stream))
    return review_git.git(repo, "rev-list", "--reverse", "docs").decode().splitlines()


def measure(repo, base, head):
    counts = []
    snapshot = review_git.snapshot

    def record(*args):
        result = snapshot(*args)
        counts.append(sum(len(files) for _, _, files in os.walk(args[-1])))
        return result

    with patch.object(review_git, "snapshot", record):
        start = perf_counter()
        report = review_git.review_commits(repo, base, head, explain=True)
        print(f"Elapsed including inventory count: {perf_counter()-start:.3f}s", file=sys.stderr)
    assert report["before_files"] == report["after_files"] == 2
    return dict(files=counts, new=[row["target"] for row in report["introduced"]],
                moves=len(report["possible_retargets"]), cleared=report["no_longer_reported"],
                report_sha256=sha256(json.dumps(report, sort_keys=True).encode()).hexdigest())


def run(size):
    with TemporaryDirectory() as temp:
        repo = Path(temp) / "assets.git"
        ids = fixture(repo, size)
        outcomes = [measure(repo, a, b) for a, b in zip(ids, ids[1:])]
        assert [row["new"] for row in outcomes] == [[], ["assets/set-0/figure%200.png", "leaf/only/"], []]
        assert [row["moves"] for row in outcomes] == [0, 1, 0]
        assert [row["cleared"] for row in outcomes] == [0, 0, 2]
        return dict(assets=size, comparisons=outcomes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=int, default=200)
    args = parser.parse_args()
    if args.assets < 2:
        parser.error("Use at least two assets")
    print(json.dumps(run(args.assets), sort_keys=True, indent=2))
