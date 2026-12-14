"""Check that reviewing an index agrees with reviewing a commit of that exact index."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_git import review_commits


# Each row chooses from the base state, an edit, another edit and deletion.
# The base deliberately lacks the image and the reference destination.
SECTIONS = ("# Setup\nStart the server.\nInspect the server logs.\n",
            "# Setup\nConnect the client.\nFind the client ID.\n")
SERVER, CLIENT = SECTIONS
VARIANTS = {
    "guide.md": (SERVER + CLIENT, CLIENT + SERVER, CLIENT + SERVER + "Updated.\n", None),
    "cover.md": ("[Server](guide.md#setup)", "[Server](guide.md#setup-1)",
                 "[Server](guide.md#missing)", None),
    "café icon.png": (None, "image", "", "replacement"),
    "more/extra.md": (None, "# Help\nMore", "# About\nMore", ""),
    "more/read.md": ("[Help][h]\n\n[h]: extra.md#help", "[Help](extra.md#about)",
                     "[Go](../guide.md#setup)", None),
    "other.md": ("# Other\n[Read](guide.md#setup-1)", "# Other\n[Read](guide.md#setup)",
                 "# Other\n[Read](guide.md#setup-1)\n[New](cover.md)", None),
    "assets.md": ("![icon](caf%C3%A9%20icon.png)", "![icon](no-icon.png)",
                  '<a href="more/extra.md#help">Help</a>', None),
}


def run(width, object_format):
    counts = Counter()
    with TemporaryDirectory() as temp:
        root = Path(temp) / "sample with spaces"
        root.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="Sample", GIT_COMMITTER_NAME="Sample",
                   GIT_AUTHOR_EMAIL="sample@example.invalid",
                   GIT_COMMITTER_EMAIL="sample@example.invalid")

        def git(*args, data=None):
            return subprocess.run(["git", "-C", root, *args], check=True, env=env,
                                  input=data, capture_output=True).stdout.strip().decode("ascii")

        git("init", "-q", "--object-format=" + object_format)
        git("config", "gc.auto", "0")
        zero = "0" * (40 if object_format == "sha1" else 64)
        inputs = dict(VARIANTS)
        inputs["index.md"] = ("[Open](cover.md)\n[More](more/read.md)\n[Other](other.md)",)
        entries = {}
        for path, variants in inputs.items():
            rows = []
            for text in variants:
                if text is None:
                    row = f"0 {zero}"
                else:
                    oid = git("hash-object", "-w", "--stdin", data=text.encode())
                    row = f"100644 {oid}"
                rows.append(f"{row}\t{path}\0".encode())
            entries[path] = rows
            # Deliberately keep a working tree that disagrees with every staged version.
            target = root / path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_text("[Unstaged](must-not-appear.md)", encoding="utf-8")

        def stage(selection):
            content = b"".join(rows[selection.get(name, 0)] for name, rows in entries.items())
            git("update-index", "-z", "--index-info", data=content)

        stage({})
        base = git("commit-tree", git("write-tree"), "-m", "Base")
        git("update-ref", "HEAD", base)
        index = root / ".git" / "index"
        for states in product(range(4), repeat=width):
            stage(dict(zip(VARIANTS, states)))
            original = index.read_bytes()
            options = dict(follow_edits=True, explain=True)
            staged = review_commits(root, "HEAD", staged=True, **options)
            if index.read_bytes() != original:
                raise RuntimeError(f"Index changed during review at {states}")
            head = git("commit-tree", git("write-tree"), "-p", base, "-m", "Candidate")
            committed = review_commits(root, base, head, **options)
            assert staged.pop("head_kind") == "index"
            assert staged.pop("head_commit") is None
            assert committed.pop("head_commit") == head
            if staged != committed or "must-not-appear" in json.dumps(staged):
                raise RuntimeError(f"Review mismatch at {states}")
            counts.update(comparisons=1, introduced=len(staged["introduced"]),
                          possible_retargets=len(staged["possible_retargets"]),
                          cleared=staged["no_longer_reported"])
            if counts["comparisons"] % 512 == 0:
                print(counts["comparisons"], file=sys.stderr, flush=True)
    root = Path(__file__).resolve().parents[1]
    paths = [root / name for name in ("review_git.py", "review_docs.py", "compare_sections.py",
                                      "check_links.py")] + [Path(__file__)]
    return dict(width=width, object_format=object_format, scores=counts,
                sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in paths})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, choices=range(1, len(VARIANTS)+1), default=2)
    parser.add_argument("--object-format", choices=("sha1", "sha256"), default="sha1")
    args = parser.parse_args()
    print(json.dumps(run(args.width, args.object_format), sort_keys=True, indent=2))
