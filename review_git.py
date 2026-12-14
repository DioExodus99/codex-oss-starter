"""Review two local commits without switching branches or changing the index."""
import argparse
import os
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from check_links import IGNORE
from review_docs import add_report_options, report_result, review


def git(repo, *args, data=None):
    # Never fetch missing objects, run a pager or use a replacement ref.
    env = dict(os.environ, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1",
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(key, None)
    p = subprocess.run(["git", "--no-pager", "-C", str(repo), *args],
                       input=data, capture_output=True, env=env)
    if p.returncode:
        raise ValueError(f"Git {args[0]} failed. Check the repository and local history.")
    return p.stdout


def commit(repo, ref):
    if not ref or ref.startswith("-") or any(c in ref for c in "\r\n\0"):
        raise ValueError("Invalid revision")
    return git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()


def relative_path(name):
    parts = name.split("/")
    if any(p in ("", ".", "..") or "\\" in p or PureWindowsPath(p).drive for p in parts):
        raise ValueError("Unsupported snapshot path")
    if os.name == "nt" and any(":" in p or p.endswith((" ", ".")) or
                               PureWindowsPath(p).is_reserved() for p in parts):
        raise ValueError("Unsupported Windows snapshot path")
    return Path(*parts)


def snapshot(repo, revision, root):
    root.mkdir()
    blobs = []
    for row in git(repo, "ls-tree", "-rz", "--full-tree", revision).split(b"\0"):
        if not row:
            continue
        meta, name = row.split(b"\t", 1)
        mode, kind, oid = meta.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            continue
        rel = relative_path(name.decode("utf-8"))
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation also catches case collisions on insensitive filesystems.
        target.touch(exist_ok=False)
        if rel.suffix.lower() == ".md" and IGNORE.isdisjoint(rel.parts):
            blobs.append((oid, target))

    # Only read Markdown bytes. No checkouts, filters, hooks or project code.
    for start in range(0, len(blobs), 32):
        batch = blobs[start:start+32]
        data = git(repo, "cat-file", "--batch", data=b"".join(oid + b"\n" for oid, _ in batch))
        offset = 0
        for oid, target in batch:
            end = data.index(b"\n", offset)
            fields = data[offset:end].split()
            if len(fields) != 3 or fields[:2] != [oid, b"blob"]:
                raise ValueError("Missing Markdown content in local Git history")
            offset = end + 1
            stop = offset + int(fields[2])
            if data[stop:stop+1] != b"\n":
                raise ValueError("Incomplete Git object")
            target.write_bytes(data[offset:stop])
            offset = stop + 1


def review_commits(repo, base, head="HEAD", *, merge_base=False, explain=False, follow_edits=False):
    repo = Path(repo).resolve()
    if not repo.is_dir() or not shutil.which("git"):
        raise ValueError("A local Git repository and Git executable are required")
    first, last = commit(repo, base), commit(repo, head)
    if merge_base:
        first = git(repo, "merge-base", first, last).decode().strip()
    with TemporaryDirectory(prefix="review-docs-") as temp:
        before, after = Path(temp) / "before", Path(temp) / "after"
        snapshot(repo, first, before)
        snapshot(repo, last, after)
        report = review(before, after, explain=explain, follow_edits=follow_edits)
        return dict(report, base_commit=first, head_commit=last)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", help="existing local branch, tag or commit")
    parser.add_argument("head", nargs="?", default="HEAD")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--merge-base", action="store_true",
                        help="compare from the common ancestor of base and head")
    add_report_options(parser)
    args = parser.parse_args()
    try:
        result = review_commits(args.repo, args.base, args.head,
                                merge_base=args.merge_base, explain=args.explain,
                                follow_edits=args.follow_edits)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    if args.format == "text":
        print(f"Reviewing {result['base_commit'][:12]}..{result['head_commit'][:12]}")
    return report_result(result, args.format, args.fail_on)


if __name__ == "__main__":
    sys.exit(main())
