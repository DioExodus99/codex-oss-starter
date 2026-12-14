"""Replay a README from each public pull request using local, verified inputs."""
import argparse
from hashlib import sha1
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from review_git import review_commits


def read_blob(folder, item, side):
    path = folder / (item[side + "_blob"] + ".md")
    data = path.read_bytes()
    # Git blob identity includes the object header.
    if sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() != item[side + "_blob"]:
        raise ValueError(f"Wrong source file for {item['repo']} {side}")
    return data


def run_case(folder, item):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)

        def git(*args):
            subprocess.run(["git", "-C", tmp, "-c", "user.name=Local fixture",
                            "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                            "-c", "core.autocrlf=false", *args], check=True, capture_output=True)

        git("init", "--template=", "-q")
        for side in ("before", "after"):
            (root / "README.md").write_bytes(read_blob(folder, item, side))
            git("add", "README.md")
            git("commit", "-qm", f"Local {side} fixture")

        forward = review_commits(root, "HEAD~1", "HEAD", merge_base=True)
        reverse = review_commits(root, "HEAD", "HEAD~1")
        same = review_commits(root, "HEAD", "HEAD")

        def score(report):
            return dict(new_missing_anchors=sorted(f["line"] for f in report["introduced"]
                                                   if f["reason"] == "missing anchor"),
                        other_new=sum(f["reason"] != "missing anchor" for f in report["introduced"]),
                        moved=len(report["possible_retargets"]),
                        cleared=report["no_longer_reported"])

        return dict(repo=item["repo"], pr=item["pr"], repair=score(forward),
                    reversal=score(reverse), unchanged=score(same))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    items = json.loads((HERE / "pr-snapshots.json").read_text(encoding="utf-8"))
    print(json.dumps([run_case(args.folder, item) for item in items], indent=2))


if __name__ == "__main__":
    main()
