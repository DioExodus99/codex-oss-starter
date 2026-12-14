"""Trace one Markdown heading bookmark across a bounded first-parent Git history."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import unquote

from compare_sections import index
from review_git import commit, git, relative_path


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
    return oid.decode("ascii")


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


def trace(repo, document, fragment, base, head="HEAD", *, limit=100):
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
    events = []
    previous = None
    for revision in revisions:
        oid = markdown_blob(repo, revision, document)
        if revision == first and not oid:
            raise ValueError("Base must contain a tracked regular Markdown file")
        if oid == previous:
            continue
        previous = oid
        if oid is None:
            events.append(dict(commit=revision, status="unavailable"))
            continue
        text = git(repo, "cat-file", "blob", oid).decode("utf-8-sig")
        lines = {}
        _, bodies = index(text, heading_lines=lines)
        if revision == first:
            key = initial_identity(bodies, anchor, lines)
        events.append(dict(commit=revision, **observe(key, anchor, lines, bodies)))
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
    args = parser.parse_args()
    try:
        result = trace(args.repo, args.document, args.fragment, args.base, args.head, limit=args.limit)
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
            print(f"{event['commit'][:12]} {event['status']}{details}")
        if result["first_change"]:
            print(f"First revision to review: {result['first_change']}")
    return int(result["first_change"] is not None)


if __name__ == "__main__":
    sys.exit(main())
