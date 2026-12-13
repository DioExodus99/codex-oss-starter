"""Look for valid Markdown anchors that now lead to a different section."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
from typing import NamedTuple

from check_links import sections, slug


class Move(NamedTuple):
    old_anchor: str
    new_anchor: str
    old_line: int
    new_line: int


def index(text):
    """Group by heading slug and the exact body up to the next heading."""
    lines = text.splitlines()
    headings = list(sections(lines))
    bodies = defaultdict(list)
    anchors = set()
    for i, heading in enumerate(headings):
        stop = headings[i+1].line - 1 if i+1 < len(headings) else len(lines)
        body = "\n".join(lines[heading.end_line:stop]).strip("\n")
        if heading.anchor:
            anchors.add(heading.anchor)
        if body.strip():
            bodies[slug(heading.title), body].append(heading)
    return anchors, bodies


def compare(original, revised):
    """Compare indexes. Suppress ambiguous, empty, removed and edited bodies."""
    _, old = original
    anchors, new = revised
    for key, candidates in old.items():
        matches = new.get(key, ())
        if len(candidates) != 1 or len(matches) != 1:
            continue
        before, after = candidates[0], matches[0]
        if before.anchor in anchors and before.anchor != after.anchor and after.anchor:
            yield Move(before.anchor, after.anchor, before.line, after.line)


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
            print(f"Check #{m.old_anchor} (old line {m.old_line}): "
                  f"the same body is now at #{m.new_anchor} (new line {m.new_line}).")
        print(f"Possible section retargets: {len(moves)}.")
    return int(bool(moves))


if __name__ == "__main__":
    sys.exit(main())
