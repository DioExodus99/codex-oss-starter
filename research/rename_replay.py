"""Stage file moves, check every suggested URL, then try the repairs in a disposable copy."""
import argparse
from collections import Counter
from itertools import product
import json
import os
from pathlib import Path
import posixpath
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_git import review_commits


PARTS = ("quick start", "account#A", "café", "文档", "double%23", "-intro",
         "x+y", "a(b)", "[draft]", "before'after", "x&y", "semi;colon")
SCENARIOS = ("exact", "edited", "previous-copy", "new-copy", "occupied",
             "missing", "invalid-anchor", "ambiguous-anchor")


def replay(width, fmt):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               GIT_AUTHOR_NAME="Example", GIT_COMMITTER_NAME="Example",
               GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
    with TemporaryDirectory() as temp:
        root = Path(temp) / "sample project"
        root.mkdir()

        def git(*args):
            return subprocess.run(["git", "-C", root, *args], env=env, check=True,
                                  capture_output=True).stdout.decode("ascii").strip()

        def write(name, text):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))

        git("init", "-q", "--template=", "--object-format=" + fmt)
        git("config", "core.autocrlf", "false")
        git("config", "gc.auto", "0")
        documents = []
        links = {}
        sources = {"index.md": [], "team/notes/links.md": []}
        numbers = Counter()
        for i, (case, folder, stem) in enumerate(product(SCENARIOS, PARTS[:width], PARTS[:width])):
            old = f"old/guide {i}.md"
            new = f"guides/{folder}/{stem}-{i}.MD"
            body = f"# Setup\nUse device {i}.\n"
            if case == "invalid-anchor":
                body = f"# Start\nUse device {i}.\n"
            elif case == "ambiguous-anchor":
                body += '<a id="setup"></a>\n'
            write(old, body)
            if case == "occupied":
                write(new, f"# Previous\nPreviously used by {i}.")
            if case == "previous-copy":
                write(f"duplicate/{i}.md", body)
            documents.append((case, old, new, body, i))
            for source, lines in sources.items():
                prefix = "../../" if source != "index.md" else ""
                for template, start, suffix in (
                    ("[Setup]({})", prefix, "#setup"),
                    ('<a href="{}">Open</a>', "/", "?view=page#setup"),
                    ("![Guide]({})", prefix, ""),
                    (f"[Open][r{i}]\n\n[r{i}]: {{}}", prefix, "#setup"),
                ):
                    target = start + quote(old) + suffix
                    lines.append((template, target))
                    expected = case == "exact" or (not suffix and case in ("invalid-anchor", "ambiguous-anchor"))
                    links[source, numbers[source] + 1] = (target, case, new, expected)
                    numbers[source] += 2 + template.count("\n")

        def write_sources(repairs):
            for source, lines in sources.items():
                text = "\n\n".join(template.format(repairs.get((source, url), url))
                                    for template, url in lines)
                write(source, text + "\n")

        write_sources({})
        git("add", "-A")
        git("commit", "-qm", "Before")
        base = git("rev-parse", "HEAD")
        for case, old, new, body, i in documents:
            (root / old).unlink()
            if case != "missing":
                write(new, body + ("More text.\n" if case == "edited" else ""))
            if case == "previous-copy":
                (root / f"duplicate/{i}.md").unlink()
            if case == "new-copy":
                write(f"duplicate/{i}.md", body)
        git("add", "-A")
        staged = review_commits(root, base, staged=True, find_renames=True)
        git("commit", "-qm", "After")
        committed = review_commits(root, base, "HEAD", find_renames=True)
        assert staged.pop("head_kind") == "index" and staged.pop("head_commit") is None
        committed.pop("head_commit")
        assert staged == committed
        assert len(staged["introduced"]) == len(links)
        assert {(row["source"], row["line"]) for row in staged["introduced"]} == set(links)
        assert not staged["possible_retargets"]
        counts = {case: Counter() for case in SCENARIOS}
        repairs = {}
        for finding in staged["introduced"]:
            source, target = finding["source"], finding["target"]
            assert finding["reason"] == "missing"
            original_target, case, new, expected = links[source, finding["line"]]
            assert original_target == target
            suggestion = finding.get("suggested_target")
            counts[case].update(missing=1, suggested=int(bool(suggestion)))
            assert bool(suggestion) == expected, (case, finding)
            if suggestion:
                url = urlsplit(suggestion)
                original = urlsplit(target)
                assert not url.scheme and not url.netloc
                assert (url.query, url.fragment) == (original.query, original.fragment)
                assert url.path.startswith("/") == target.startswith("/")
                path = posixpath.normpath(posixpath.join(posixpath.dirname(source), unquote(url.path)))
                assert path.lstrip("/") == new
                repairs[source, target] = suggestion
        write_sources(repairs)
        git("add", "-A")
        repaired = review_commits(root, "HEAD", staged=True)
        total = sum(row["suggested"] for row in counts.values())
        assert repaired["no_longer_reported"] == total
        assert not repaired["introduced"] and not repaired["possible_retargets"]
        return dict(width=width, object_format=fmt, cases=counts, cleared=total,
                    remaining=repaired["current_problems"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, choices=range(1, len(PARTS)+1), default=2)
    parser.add_argument("--object-format", choices=("sha1", "sha256"), default="sha1")
    options = parser.parse_args()
    print(json.dumps(replay(options.width, options.object_format), indent=2, sort_keys=True))
