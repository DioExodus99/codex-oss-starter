"""Trace one Markdown heading bookmark across a bounded first-parent Git history."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import unquote

from compare_sections import index
from review_git import (add_rename_option, commit, git, read_blobs, relative_path,
                        renamed_documents, tree_entries)


def history(repo, start, end, limit):
    """Require the exact start commit, including when it is a merge base."""
    if not 1 <= limit <= 1000:
        raise ValueError("Choose a limit of 1 to 1000 commits including the base")
    revisions = git(repo, "rev-list", "--first-parent", f"--max-count={limit}", end)
    newer = revisions.decode("ascii").splitlines()
    if start not in newer:
        raise ValueError("Base not found within this first-parent history. "
                         "Check the range, local history and --limit.")
    return newer[:newer.index(start) + 1][::-1]


def markdown_blob(repo, revision, document):
    """Read a literal, repository-relative tree entry. Never dereference links."""
    entry = git(repo, "ls-tree", "--full-tree", "-z", revision, "--", ":(literal)" + document)
    if not entry:
        return None
    meta, name = entry.rstrip(b"\0").split(b"\t", 1)
    mode, kind, oid = meta.split()
    if name != document.encode("utf-8") or kind != b"blob" or mode not in (b"100644", b"100755"):
        return None
    return oid


def changed_blobs(repo, revisions, document):
    """Read one base entry and compare explicit first-parent pairs in one Git process."""
    first = markdown_blob(repo, revisions[0], document)
    if not first:
        raise ValueError("Base must contain a tracked regular Markdown file")
    changes = [(revisions[0], first)]
    if len(revisions) == 1:
        return changes
    pairs = "".join(f"{new} {old}\n" for old, new in zip(revisions, revisions[1:]))
    data = git(repo, "diff-tree", "--stdin", "--raw", "-r", "-z", "--no-abbrev",
               "--no-abbrev-commit", "--no-renames", "--no-ext-diff", "--no-textconv",
               "--no-relative", "--ignore-submodules=none", "--", ":(top,literal)" + document,
               data=pairs.encode("ascii"))
    fields = iter(data.split(b"\0"))
    positions = {oid.encode("ascii"): i for i, oid in enumerate(revisions)}
    position = 0
    target = document.encode("utf-8")
    for field in fields:
        if not field:
            if next(fields, None) is not None:
                raise ValueError("Unexpected empty Git record")
            return changes
        if not field.startswith(b":"):
            if positions.get(field, -1) <= position:
                raise ValueError("Unexpected Git history order")
            position = positions[field]
            continue
        name = next(fields, None)
        if not position or not name:
            raise ValueError("Incomplete Git history record")
        # A directory can temporarily replace the file. Ignore its descendants.
        if name != target:
            continue
        _, mode, _, oid, _ = field.split()
        current = oid if mode in (b"100644", b"100755") else None
        if current != changes[-1][1]:
            changes.append((revisions[position], current))
    raise ValueError("Unterminated Git history record")


def initial_identity(bodies, anchor, lines):
    if anchor not in lines:
        raise ValueError("Base needs an unambiguous generated heading anchor")
    for key, headings in bodies.items():
        if len(headings) == 1 and headings[0].anchor == anchor:
            return key
    raise ValueError("Base needs a unique nonempty section body or explicit marker")


def observe(key, anchor, lines, bodies):
    candidates = bodies.get(key, ())
    heading = candidates[0] if len(candidates) == 1 else None
    if not heading or heading.anchor not in lines:
        return dict(status="unverified", landing_line=lines.get(anchor))
    status = "same" if heading.anchor == anchor else "moved"
    if anchor not in lines:
        status = "unresolved"
    return dict(status=status, landing_line=lines.get(anchor),
                matched_line=heading.line, matched_anchor=heading.anchor)


def trace(repo, document, fragment, base, head="HEAD", *, limit=100, find_renames=False):
    """Compare every changed blob to the fixed base identity, even after a gap."""
    document = relative_path(document).as_posix()
    if Path(document).suffix.lower() != ".md":
        raise ValueError("Use a repository-relative .md path")
    anchor = unquote(fragment.removeprefix("#"), errors="strict")
    if not anchor:
        raise ValueError("Provide a heading anchor")
    repo = Path(repo).resolve()
    first, last = commit(repo, base), commit(repo, head)
    revisions = history(repo, first, last, limit)
    changes = changed_blobs(repo, revisions, document)
    unique = list(dict.fromkeys(oid for _, oid in changes if oid is not None))
    observations = {None: dict(status="unavailable")}
    for oid, raw in zip(unique, read_blobs(repo, unique), strict=True):
        lines = {}
        _, bodies = index(raw.decode("utf-8-sig"), heading_lines=lines)
        if oid == unique[0]:
            key = initial_identity(bodies, anchor, lines)
        observations[oid] = observe(key, anchor, lines, bodies)
    events = [dict(commit=revision, **observations[oid]) for revision, oid in changes]
    if find_renames:
        # Only inspect the first disappearance. Keep following the reader's original URL.
        lost = next((event for event in events if event["status"] == "unavailable"), None)
        if lost:
            revision = lost["commit"]
            parent = revisions[revisions.index(revision) - 1]
            moves = renamed_documents(tree_entries(repo, parent), tree_entries(repo, revision))
            if document in moves:
                lost["suggested_document"] = moves[document]
    first_change = next((e["commit"] for e in events if e["status"] != "same"), None)
    return dict(schema_version=1, document=document, anchor=anchor,
                base_commit=first, head_commit=last, commits_checked=len(revisions),
                match="explicit_anchor" if key[0] == "marker" else "exact_body",
                first_change=first_change, events=events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", help="repository-relative Markdown path")
    parser.add_argument("fragment", help="generated heading anchor, e.g. setup-1")
    parser.add_argument("base", help="local commit where the bookmark was correct")
    parser.add_argument("head", nargs="?", default="HEAD")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--limit", type=int, default=100, help="maximum commits including base and head")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    add_rename_option(parser)
    args = parser.parse_args()
    try:
        result = trace(args.repo, args.document, args.fragment, args.base, args.head,
                       limit=args.limit, find_renames=args.find_renames)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    if args.format == "json":
        print(json.dumps(result))
    else:
        print(f"Checked {result['commits_checked']} commits using {result['match']}.")
        for event in result["events"]:
            details = ""
            if event.get("landing_line"):
                details += f" | bookmark line {event['landing_line']}"
            if "matched_anchor" in event:
                details += f" | match #{event['matched_anchor']} line {event['matched_line']}"
            if "suggested_document" in event:
                details += f" | identical file at {json.dumps(event['suggested_document'], ensure_ascii=False)}"
            print(f"{event['commit'][:12]} {event['status']}{details}")
        if result["first_change"]:
            print(f"First revision to review: {result['first_change']}")
    return int(result["first_change"] is not None)


if __name__ == "__main__":
    sys.exit(main())
