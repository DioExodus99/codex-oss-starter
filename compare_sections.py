"""Look for valid Markdown anchors that now lead to a different section."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import NamedTuple

from check_links import Section, anchor_counts, print_output, sections, title_slug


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
    matched_lines: int = 0


class SectionEvidence(NamedTuple):
    heading: Section
    marker: str | None
    marker_line: int | None
    signature: tuple[str, str] | None


def index(text, *, heading_lines=None, evidence=None):
    """Prefer an explicit section name. Otherwise compare the slug and exact body."""
    # Match text-mode file reads, including when Git supplies a raw decoded blob.
    # str.splitlines() would treat e.g. U+2028 inside prose as a new Markdown line.
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    headings = list(sections(lines))
    bodies = defaultdict(list)
    counts = anchor_counts(lines, headings)
    anchors = {h.anchor for h in headings if h.anchor and counts[h.anchor] == 1}
    if heading_lines is not None:
        heading_lines.update((h.anchor, h.line) for h in headings if h.anchor in anchors)
    for i, heading in enumerate(headings):
        stop = headings[i+1].line - 1 if i+1 < len(headings) else len(lines)
        body = "\n".join(lines[heading.end_line:stop]).strip("\n")
        first = next((line for line in body.split("\n") if line.strip()), "")
        marker = MARKER.fullmatch(first)
        name = None
        if marker:
            name = marker[2]
            if counts[name] == 1 and name not in anchors:
                bodies["marker", name].append(heading)
            else:
                name = None
        elif body.strip():
            bodies["body", title_slug(heading.title), body].append(heading)
        if evidence is not None:
            line = None
            prose = body
            if marker:
                offset = lines.index(first, heading.end_line, stop)
                line = offset + 1 if name else None
                prose = "\n".join(lines[offset + 1:stop]).strip("\n")
            signature = (title_slug(heading.title), prose) if prose.strip() else None
            evidence.append(SectionEvidence(heading, name, line, signature))
    return anchors, bodies


def marker_conflicts(before, after, anchors):
    """Find surviving markers whose unique original instructions now occur elsewhere."""
    def unique(rows):
        found = {}
        for row in rows:
            if row.signature is not None:
                found[row.signature] = None if row.signature in found else row
        return found

    current = {row.marker: row for row in after if row.marker}
    destinations = unique(after)
    for signature, previous in unique(before).items():
        if not previous or previous.marker not in current:
            continue
        landing = current[previous.marker]
        other = destinations.get(signature)
        if not other or other == landing:
            continue
        replacement = other.marker or other.heading.anchor
        if other.marker or replacement in anchors:
            yield (Move(previous.marker, replacement, previous.marker_line, other.heading.line),
                   landing.marker_line)


def line_index(bodies):
    """Map each distinctive line to its sole location, retaining duplicate vetoes."""
    locations = {}
    lengths = {}
    for key, headings in bodies.items():
        if key[0] != "body":
            continue
        _, title, body = key
        lines = [line.strip() for line in body.split("\n") if line.strip()]
        for heading in headings:
            lengths[heading] = len(lines)
            for offset, line in enumerate(lines):
                if sum(c.isalnum() for c in line) < 12:
                    continue
                token = (title, line)
                locations[token] = None if token in locations else (heading, offset)
    return locations, lengths


def edited_pairs(old, new):
    """Only accept reciprocal, ordered matches covering at least two thirds on both sides."""
    left, old_lengths = line_index(old)
    right, new_lengths = line_index(new)
    forward, backward = defaultdict(set), defaultdict(set)
    pairs = defaultdict(list)
    for token, previous in left.items():
        current = right.get(token)
        if not previous or not current:
            continue
        before, i = previous
        after, j = current
        forward[before].add(after)
        backward[after].add(before)
        pairs[before, after].append((i, j))
    for (before, after), offsets in pairs.items():
        if len(forward[before]) != 1 or len(backward[after]) != 1:
            continue
        count = len(offsets)
        if count < 2 or count * 3 < 2 * max(old_lengths[before], new_lengths[after]):
            continue
        if all(a[1] < b[1] for a, b in zip(offsets, offsets[1:])):
            yield before, after, count


def add_edit_option(parser):
    parser.add_argument("--follow-edits", action="store_true",
                        help="also suggest moves supported by distinctive unchanged lines")


def compare(original, revised, *, follow_edits=False):
    """Compare indexes. Require one unambiguous match and a surviving old anchor."""
    original_anchors, old = original
    anchors, new = revised
    claimed = set()
    for key, candidates in old.items():
        matches = new.get(key, ())
        if len(candidates) != 1 or len(matches) != 1:
            continue
        before, after = candidates[0], matches[0]
        if follow_edits:
            claimed.add(before)
        if (before.anchor in original_anchors and before.anchor in anchors
                and before.anchor != after.anchor and after.anchor in anchors):
            stable = key[1] if key[0] == "marker" else None
            yield Move(before.anchor, after.anchor, before.line, after.line, stable)

    if follow_edits:
        for before, after, count in edited_pairs(old, new):
            if (before not in claimed and before.anchor in original_anchors
                    and before.anchor in anchors and before.anchor != after.anchor
                    and after.anchor in anchors):
                yield Move(before.anchor, after.anchor, before.line, after.line, matched_lines=count)


def move_record(move):
    record = move._asdict()
    if not move.matched_lines:
        del record["matched_lines"]
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    add_edit_option(parser)
    args = parser.parse_args()
    try:
        original, revised = [index(p.read_text(encoding="utf-8-sig"))
                             for p in (args.before, args.after)]
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))
    moves = list(compare(original, revised, follow_edits=args.follow_edits))
    if args.format == "json":
        print(json.dumps({"schema_version": 1, "possible_retargets": [move_record(m) for m in moves]}))
    else:
        for m in moves:
            evidence = f"anchor #{m.stable_anchor}" if m.stable_anchor else "the same body"
            if m.matched_lines:
                evidence = f"a match on {m.matched_lines} unchanged lines"
            print_output(f"Check #{m.old_anchor} (old line {m.old_line}): "
                         f"{evidence} is now at #{m.new_anchor} (new line {m.new_line}).")
        print(f"Possible section retargets: {len(moves)}.")
    return int(bool(moves))


if __name__ == "__main__":
    sys.exit(main())
