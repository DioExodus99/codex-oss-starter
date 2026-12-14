"""Look for valid Markdown anchors that now lead to a different section."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

from check_links import anchor_counts, sections, slug


MARKER = re.compile(
    r""" {0,3}<a[ \t]+(?:name|id)[ \t]*=[ \t]*(["'])([A-Za-z][A-Za-z0-9_.:-]*)\1[ \t]*></a>[ \t]*""",
    re.IGNORECASE | re.ASCII,
)


class Move(NamedTuple):
    old_anchor: str
    new_anchor: str
    old_line: int
    new_line: int
    stable_anchor: str | None = None


def index(text, *, heading_lines=None):
    """Prefer an explicit section name. Otherwise compare the slug and exact body."""
    lines = text.splitlines()
    headings = list(sections(lines))
    bodies = defaultdict(list)
    counts = anchor_counts(lines, headings)
    anchors = {h.anchor for h in headings if h.anchor and counts[h.anchor] == 1}
    if heading_lines is not None:
        heading_lines.update((h.anchor, h.line) for h in headings if h.anchor in anchors)
    for i, heading in enumerate(headings):
        stop = headings[i+1].line - 1 if i+1 < len(headings) else len(lines)
        body = "\n".join(lines[heading.end_line:stop]).strip("\n")
        first = next((line for line in body.splitlines() if line.strip()), "")
        marker = MARKER.fullmatch(first)
        if marker:
            name = marker[2]
            if counts[name] == 1 and name not in anchors:
                bodies["marker", name].append(heading)
        elif body.strip():
            bodies["body", slug(heading.title), body].append(heading)
    return anchors, bodies


def compare(original, revised):
    """Compare indexes. Require one unambiguous match and a surviving old anchor."""
    original_anchors, old = original
    anchors, new = revised
    for key, candidates in old.items():
        matches = new.get(key, ())
        if len(candidates) != 1 or len(matches) != 1:
            continue
        before, after = candidates[0], matches[0]
        if (before.anchor in original_anchors and before.anchor in anchors
                and before.anchor != after.anchor and after.anchor in anchors):
            stable = key[1] if key[0] == "marker" else None
            yield Move(before.anchor, after.anchor, before.line, after.line, stable)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()
    try:
        original, revised = [index(p.read_text(encoding="utf-8-sig"))
                             for p in (args.before, args.after)]
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))
    moves = list(compare(original, revised))
    if args.format == "json":
        print(json.dumps({"schema_version": 1, "possible_retargets": [m._asdict() for m in moves]}))
    else:
        for m in moves:
            evidence = f"anchor #{m.stable_anchor}" if m.stable_anchor else "the same body"
            print(f"Check #{m.old_anchor} (old line {m.old_line}): "
                  f"{evidence} is now at #{m.new_anchor} (new line {m.new_line}).")
        print(f"Possible section retargets: {len(moves)}.")
    return int(bool(moves))


if __name__ == "__main__":
    sys.exit(main())
