"""Trace one Markdown heading or marker bookmark across a bounded first-parent Git history."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import unquote

from check_links import print_output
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
        raise ValueError("Base needs a unique heading anchor or a supported explicit marker")
    for key, headings in bodies.items():
        if len(headings) == 1 and headings[0].anchor == anchor:
            return key
    raise ValueError("Base needs a unique nonempty section body or explicit marker")


def heading_observation(anchor, lines, heading):
    if not heading or heading.anchor not in lines:
        return dict(status="unverified", landing_line=lines.get(anchor))
    status = "same" if heading.anchor == anchor else "moved"
    if anchor not in lines:
        status = "unresolved"
    return dict(status=status, landing_line=lines.get(anchor),
                matched_line=heading.line, matched_anchor=heading.anchor)


def marker_observation(anchor, evidence, signature, lines, *, heading_anchor=None):
    """A surviving explicit address can disagree with its original instructions."""
    landing = next((s for s in evidence if s.marker == anchor), None)
    if landing is None:
        return dict(status="unverified", landing_line=lines.get(heading_anchor or anchor))
    if signature and landing.signature != signature:
        matches = [s for s in evidence if s.signature == signature]
        if len(matches) == 1:
            other = matches[0]
            if heading_anchor:
                event = heading_observation(heading_anchor, lines, other.heading)
                event["match"] = "heading_marker_conflict"
                return event
            event = dict(status="conflict", landing_line=landing.marker_line,
                         matched_line=other.heading.line)
            if other.marker or other.heading.anchor in lines:
                event["matched_anchor"] = other.marker or other.heading.anchor
            return event
    if heading_anchor:
        return heading_observation(heading_anchor, lines, landing.heading)
    return dict(status="same", landing_line=landing.marker_line,
                matched_line=landing.marker_line, matched_anchor=anchor)


def summarize(revisions, events):
    """Count first-parent commits, including ones where the document did not change."""
    changes = {event["commit"]: event["status"] for event in events}
    status = changes[revisions[0]]
    counts = Counter()
    intervals = []
    active = None
    for revision in revisions:
        status = changes.get(revision, status)
        counts[status] += 1
        if status == "same":
            if active:
                active["next_same"] = revision
                active = None
            continue
        if active is None:
            active = dict(first=revision, next_same=None, statuses=Counter(), commits=0)
            intervals.append(active)
        active["last"] = revision
        active["statuses"][status] += 1
        active["commits"] += 1
    return dict(final_status=status, statuses=counts, intervals=intervals,
                review_commits=len(revisions) - counts["same"])


def interval_rows(result):
    intervals = result["summary"]["intervals"]
    for i, interval in enumerate(intervals):
        if len(intervals) > 50 and 25 <= i < len(intervals) - 25:
            continue
        statuses = ", ".join(f"{key} ({value})" for key, value in interval["statuses"].items())
        recovery = interval["next_same"]
        yield (interval["first"][:12], interval["last"][:12], str(interval["commits"]),
               statuses, recovery[:12] if recovery else "Open at head")


def format_summary(result, *, markdown):
    info = result["summary"]
    size = len(info["intervals"])
    raw = result["document"] + "#" + result["anchor"]
    address = "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii")
                      for c in raw[:500]).replace("`", r"\x60")
    if len(raw) > 500 or len(address) > 500:
        address = address[:497] + "..."
    lines = (["## Bookmark history", "", "```text", address, "```", ""] if markdown else [address])
    lines.extend([f"Checked {result['commits_checked']} commits. "
                  f"Commits to review: {info['review_commits']}. Final status: {info['final_status']}."])
    if size:
        lines.extend(["", "First | Last | Commits | Reasons | Next match"] if not markdown else
                     ["", "| First | Last | Commits | Reasons | Next match |",
                      "| --- | --- | ---: | --- | --- |"])
        for row in interval_rows(result):
            text = " | ".join(row)
            lines.append(f"| {text} |" if markdown else text)
        if size > 50:
            lines.extend(["", f"Showing the first and last 25 intervals. "
                          f"Use --summary --format json for all {size}."])
        lines.extend(["", "A warning calls for review. Commit counts do not measure elapsed time."])
    return "\n".join(lines)


def trace(repo, document, fragment, base, head="HEAD", *, limit=100, find_renames=False,
          summary=False, check_markers=False):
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
    direct_marker = False
    base_marker = None
    signature = None
    for oid, raw in zip(unique, read_blobs(repo, unique), strict=True):
        lines = {}
        evidence = [] if oid == unique[0] or base_marker else None
        _, bodies = index(raw.decode("utf-8-sig"), heading_lines=lines, evidence=evidence)
        if oid == unique[0]:
            base_marker = next((s for s in evidence if s.marker == anchor), None)
            if base_marker:
                key = ("marker", anchor)
                direct_marker = True
            else:
                key = initial_identity(bodies, anchor, lines)
                if check_markers and key[0] == "marker":
                    base_marker = next(s for s in evidence if s.marker == key[1])
            if base_marker:
                signature = base_marker.signature
                if signature and sum(s.signature == signature for s in evidence) != 1:
                    signature = None
        if base_marker:
            observations[oid] = marker_observation(
                base_marker.marker, evidence, signature, lines,
                heading_anchor=None if direct_marker else anchor)
        else:
            candidates = bodies.get(key, ())
            heading = candidates[0] if len(candidates) == 1 else None
            observations[oid] = heading_observation(anchor, lines, heading)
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
    result = dict(schema_version=1, document=document, anchor=anchor,
                  base_commit=first, head_commit=last, commits_checked=len(revisions),
                  match="explicit_anchor" if key[0] == "marker" else "exact_body",
                  first_change=first_change, events=events)
    if direct_marker:
        result["address_kind"] = "marker"
    if summary:
        result["summary"] = summarize(revisions, events)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("document", help="repository-relative Markdown path")
    parser.add_argument("fragment", help="generated heading or explicit marker, e.g. setup-1 or server-setup")
    parser.add_argument("base", help="local commit where the bookmark was correct")
    parser.add_argument("head", nargs="?", default="HEAD")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--limit", type=int, default=100, help="maximum commits including base and head")
    parser.add_argument("--format", choices=("text", "json", "markdown"), default="text",
                        help="Markdown always groups the history into review intervals")
    parser.add_argument("--summary", action="store_true",
                        help="group consecutive warnings in text or add intervals to JSON")
    parser.add_argument("--check-markers", action="store_true",
                        help="cross-check a heading's marker against its original instructions")
    add_rename_option(parser)
    args = parser.parse_args()
    try:
        result = trace(args.repo, args.document, args.fragment, args.base, args.head,
                       limit=args.limit, find_renames=args.find_renames, check_markers=args.check_markers,
                       summary=args.summary or args.format == "markdown")
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    if args.format == "json":
        print(json.dumps(result))
    elif "summary" in result:
        print_output(format_summary(result, markdown=args.format == "markdown"))
    else:
        print(f"Checked {result['commits_checked']} commits using {result['match']}.")
        for event in result["events"]:
            details = ""
            if event.get("landing_line"):
                details += f" | bookmark line {event['landing_line']}"
            if event["status"] == "conflict":
                details += f" | original instructions under heading on line {event['matched_line']}"
                if "matched_anchor" in event:
                    details += f" (review #{event['matched_anchor']})"
            elif "matched_anchor" in event:
                details += f" | match #{event['matched_anchor']} line {event['matched_line']}"
            if event.get("match") == "heading_marker_conflict":
                details += " | marker disagrees with original text"
            if "suggested_document" in event:
                details += f" | identical file at {json.dumps(event['suggested_document'], ensure_ascii=False)}"
            print_output(f"{event['commit'][:12]} {event['status']}{details}")
        if result["first_change"]:
            print(f"First revision to review: {result['first_change']}")
    return int(result["first_change"] is not None)


if __name__ == "__main__":
    sys.exit(main())
