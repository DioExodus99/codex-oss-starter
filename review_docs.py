"""Review two local documentation trees for new problems and changed section links."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

from check_links import (BULLET, FOOTNOTE, IGNORE, TASK_MARKER, Finding, containers, destination,
                         display_text, document_content, label_key, local_path, print_output,
                         problem, scan, section_levels, strip_underscore_emphasis, title_slug)
from compare_sections import Move, add_edit_option, compare, index, marker_conflicts


BOOKMARK_SOURCE = "<bookmarks>"


class ReviewInputError(ValueError):
    """Actionable diagnostic with no user-supplied addresses, filenames or revisions."""


def read_bookmarks(path):
    """Read an external, fixed set of local Markdown destinations once per review."""
    if path is None:
        return []
    rows = []
    with Path(path).open(encoding="utf-8-sig") as source:
        for number, line in enumerate(source, 1):
            target = line.strip()
            if not target:
                continue
            try:
                url = urlsplit(target)
                name = unquote(url.path, errors="strict").lstrip("/")
                unquote(url.fragment, errors="strict")
            except ValueError:
                raise ReviewInputError(f"Bookmark line {number} needs a valid UTF-8 address") from None
            parts = name.split("/")
            if (url.scheme or url.netloc or url.query or not url.fragment
                    or not name.lower().endswith(".md") or "\\" in name or ":" in name
                    or any(p in ("", ".", "..") or p in IGNORE for p in parts)
                    or not all(c.isprintable() for c in target)):
                raise ReviewInputError(f"Bookmark line {number} needs a local path like guide.md#setup")
            rows.append((number, target, name))
    if not rows:
        raise ReviewInputError("The bookmark list is empty")
    return rows


def collect(root, bookmarks=(), *, baseline=False, tracked=None, allow_empty=False,
            previous_links=(), resolve_path=None):
    """Index only links to sections in readable documents inside the scanned tree."""
    links = defaultdict(list)

    def visit(source, number, target, dest, fragment):
        # The checker has already decoded the address and checked every path
        # component and the heading. Keep the original spelling for reporting.
        key = (source, dest.relative_to(root).as_posix(), fragment)
        links[key].append((number, target))

    count, findings = scan(root, anchors=True, on_valid_anchor=visit, tracked=tracked,
                           previous_links=previous_links, resolve_path=resolve_path)
    if not count and not allow_empty:
        side = "base" if baseline else "proposed"
        raise ReviewInputError(f"No Markdown files in the {side} version. Check the selected "
                               "folders or revisions and ensure Markdown files are included.")
    if bookmarks:
        source = root / BOOKMARK_SOURCE
        cache = {}

        def verified_bookmark(dest, fragment):
            visit(BOOKMARK_SOURCE, number, target, dest, fragment)

        for number, target, name in bookmarks:
            error = problem(root, source, target, cache, tracked=tracked,
                            on_valid_anchor=verified_bookmark, resolve_path=resolve_path)
            dest = root / name
            if not error and dest not in cache:
                error = "expected Markdown file"
            if baseline and (error or cache[dest] is None):
                raise ReviewInputError(f"Bookmark line {number} fails in the base version "
                                       f"({error or 'unreadable document'})")
            if error:
                findings.append(Finding(BOOKMARK_SOURCE, number, error, target))
    # The scanner reports unreadable Markdown as a file finding. It cannot
    # provide a trustworthy link or section inventory for that file.
    unreadable = {f.source for f in findings if f.line is None}
    if unreadable:
        links = {key: refs for key, refs in links.items()
                 if key[0] not in unreadable and key[1] not in unreadable}
    return count, findings, links


def signature(finding):
    return finding.source, finding.reason, finding.target


def unchanged_occurrences(before, after, previous, current, candidates):
    """Reserve matching source lines before pairing up edited warnings in order."""
    old_rows = defaultdict(list)
    new_rows = defaultdict(list)
    for item in previous:
        if signature(item) in candidates:
            old_rows[item.source].append(item)
    for position, item in enumerate(current):
        if signature(item) in candidates:
            new_rows[item.source].append((position, item))
    for source, rows in new_rows.items():
        try:
            old = finding_lines(before, source, old_rows[source])
            new = finding_lines(after, source, (item for _, item in rows))
        except (ValueError, OSError, RuntimeError):
            # A partial or changing file still has findings from the scan.
            # Fall back to the original count-based pairing for this file.
            continue
        matches = Counter((signature(item), old[item.line])
                          for item in old_rows[source] if item.line in old)
        for position, item in rows:
            if item.line in new:
                key = signature(item), new[item.line]
                if matches[key]:
                    matches[key] -= 1
                    yield position


def compare_findings(previous, current, *, before=None, after=None):
    """Count extra occurrences by signature and locate them using unchanged lines."""
    remaining = Counter(map(signature, previous))
    reserved = set()
    if remaining and before is not None and after is not None:
        counts = Counter(map(signature, current))
        candidates = {key for key, count in counts.items()
                      if 0 < remaining[key] < count and key[0] != BOOKMARK_SOURCE
                      and key[2] is not None}
        if candidates:
            for position in unchanged_occurrences(before, after, previous, current, candidates):
                reserved.add(position)
                remaining[signature(current[position])] -= 1
    introduced = []
    for position, item in enumerate(current):
        if position in reserved:
            continue
        key = signature(item)
        if remaining[key]:
            remaining[key] -= 1
        else:
            introduced.append(item._asdict())
    return introduced, sum(remaining.values())


def document_path(root, document):
    path, reason = local_path(root, root, document)
    if reason or not path.is_file():
        raise ValueError("Referenced document changed during review")
    return path


def read_document(root, document):
    return document_path(root, document).read_text(encoding="utf-8-sig")


def finding_lines(root, document, items):
    """Keep only physical source lines that could disambiguate a duplicate."""
    wanted = {item.line for item in items}
    lines = {}
    with document_path(root, document).open(encoding="utf-8-sig") as handle:
        for number, line in enumerate(handle, 1):
            if number in wanted:
                lines[number] = line.removesuffix("\n")
                wanted.remove(number)
                if not wanted:
                    break
    return lines


def heading_paths(lines):
    """Track the exact and normalized titles from each heading back to its root."""
    parents = []
    for heading, level in section_levels(lines):
        while parents and parents[-1][0] >= level:
            parents.pop()
        parents.append((level, heading.title, title_slug(heading.title)))
        yield heading, tuple(p[1] for p in parents), tuple(p[2] for p in parents)


def scoped_contexts(headings, groups, repeated, ambiguous):
    """Use the full heading path when a title repeats in either version."""
    starts = [h.line for h, _, _ in headings]
    counts = Counter(names for _, _, names in headings)
    contexts = {}
    for layout in repeated:
        for row in groups[layout]:
            line = row[0][1]  # All links in this row share the same source line.
            position = bisect_right(starts, line) - 1
            if position < 0:
                continue
            h, path, names = headings[position]
            if line <= h.end_line or not names[-1]:
                continue
            if names[-1] not in ambiguous:
                path = (h.title,)
            elif len(path) == 1 or not all(names) or any(
                    counts[names[:i]] != 1 for i in range(1, len(path) + 1)):
                # Even a unique final path cannot resolve two indistinguishable parents.
                continue
            key = layout, path
            contexts[key] = None if key in contexts else row
    return contexts


ROW_LINK = re.compile(r"\[(?P<label>(?P<tick>`?)[\w .:/+#(),-]+(?P=tick))\]"
                      r"(?:(?P<inline>\([ \t]*)|\[(?P<ref>[\w .:/+#(),-]*)\])?")


def inline_row(raw, refs, line, lookup):
    """Recover reading order only when every link is a verified section."""
    # The note, quote and checkbox prefixes belong to the row layout.
    note = FOOTNOTE.match(raw)
    _, text = containers(note[2] if note else raw)
    bullet = BULLET.match(text)
    if bullet and (task := TASK_MARKER.match(text, bullet.end())):
        text = text[task.end():]
    prefix = raw[:len(raw) - len(text)]
    if any(c in text for c in "\\!"):
        return None
    # The scan groups links by anchor, so the input order may differ from the row.
    anchors = {target: (doc, anchor) for doc, anchor, target in refs}
    labels = set()
    documents, parts, ordered = [], [], []
    start = end = angled_count = code_count = 0
    expected_openings = len(refs)
    for match in ROW_LINK.finditer(text):
        if match.start() < end:
            return None
        raw_label = match["label"]
        # Require distinct visible labels. Code delimiters still matter for
        # a shortcut or collapsed reference and for matching the row layout.
        if match["tick"]:
            code_count += 1
            label = label_key(raw_label[1:-1])
        elif "_" in raw_label:
            label = label_key(strip_underscore_emphasis(raw_label))
        else:
            label = label_key(raw_label)
        if not label or label in labels:
            return None
        if match["inline"]:
            parsed = destination(text, match.end())
            if not parsed:
                return None
            target, end = parsed
            # Mask only the literal URL. Preserve the title and angle delimiters.
            angled = text.startswith("<", match.end())
            offset = match.end() + int(angled)
            stop = offset + len(target)
            if text[offset:stop] != target or stop >= end or text[stop] not in (">" if angled else " \t)"):
                return None
            angled_count += int(angled)
            parts.append(text[start:offset])
            start = stop
        else:
            # Retain both the visible label and the reference name in the layout.
            expected_openings += int(match["ref"] is not None)
            target = lookup(label_key(match["ref"] or raw_label))
            end = match.end()
        if target not in anchors:
            return None
        labels.add(label)
        doc, anchor = anchors[target]
        documents.append(doc)
        ordered.append((anchor, line, target))
    # Reject other code spans, nested links, HTML and autolinks.
    if (text.count("[") != expected_openings or text.count("`") != 2 * code_count
            or text.count("<") != angled_count or text.count(">") != angled_count):
        return None
    if Counter(target for _, _, target in ordered) != Counter(target for _, _, target in refs):
        return None
    parts.append(text[start:])
    return tuple(documents), (prefix, *parts), ordered


def candidate_links(links, candidates):
    """Keep verified neighbors so a link's position counts the entire menu."""
    rows = {(source, line) for (source, doc, _), refs in links.items()
            if source != BOOKMARK_SOURCE and (source, doc) in candidates
            for line, _ in refs}
    by_source = defaultdict(list)
    for (source, doc, anchor), refs in links.items():
        for line, target in refs:
            if (source, line) in rows:
                by_source[source].append((doc, anchor, line, target))
    return by_source


def source_rows(lines, refs):
    """Match the sequence of destination documents as well as surrounding text."""
    definitions = None

    def lookup(key):
        nonlocal definitions
        if definitions is None:
            definitions = {}
            # Only reference menus need the document's block-level definitions.
            document_content(lines, definitions)
        return definitions.get(key)

    by_line = defaultdict(list)
    for doc, anchor, line, target in refs:
        by_line[line].append((doc, anchor, target))
    groups = defaultdict(list)
    for line, row in by_line.items():
        if line > len(lines):
            continue
        text = lines[line - 1]
        if len(row) > 1:
            parsed = inline_row(text, row, line, lookup)
            if parsed:
                documents, parts, ordered = parsed
                groups[documents, parts].append(ordered)
            continue
        doc, anchor, target = row[0]
        # Retain the whole line for a reference whose definition is elsewhere.
        if text.count(target) == 1:
            context = tuple(text.split(target, 1))
        else:
            context = (text,)
        groups[(doc,), context].append([(anchor, line, target)])
    return groups


def matched_rows(before, after, old_links, links, candidates):
    old = candidate_links(old_links, candidates)
    for source, refs in candidate_links(links, candidates).items():
        old_lines = read_document(before, source).split("\n")
        lines = read_document(after, source).split("\n")
        previous = source_rows(old_lines, old[source])
        current = source_rows(lines, refs)
        # If a layout repeats on either side, both versions need heading context.
        repeated = []
        for key, rows in current.items():
            earlier = previous.get(key)
            if not earlier:
                continue
            if len(earlier) == len(rows) == 1:
                documents, _ = key
                yield source, documents, earlier[0], rows[0]
            else:
                repeated.append(key)
        if repeated:
            old_headings = list(heading_paths(old_lines))
            headings = list(heading_paths(lines))
            ambiguous = set()
            for version in (old_headings, headings):
                counts = Counter(names[-1] for _, _, names in version)
                ambiguous.update(name for name, count in counts.items() if count > 1)
            left = scoped_contexts(old_headings, previous, repeated, ambiguous)
            right = scoped_contexts(headings, current, repeated, ambiguous)
            for key, row in right.items():
                if row and left.get(key):
                    (documents, _), _ = key
                    yield source, documents, left[key], row


def matched_links(before, after, old_links, links, moves, candidates, alternatives):
    """Keep a decision per occurrence, even if two links now have the same URL."""
    decisions = defaultdict(list)
    for source, documents, previous, current in matched_rows(before, after, old_links, links, candidates):
        for i, (doc, prior, present) in enumerate(zip(documents, previous, current, strict=True), 1):
            if not moves.get(doc):
                continue
            aliases = alternatives.get(doc, {})
            old_anchor, _, _ = prior
            anchor, line, target = present
            move = moves[doc].get(old_anchor)
            repaired = ((move is not None and move.new_anchor == anchor)
                        or aliases.get(old_anchor) == anchor)
            if repaired or len(current) > 1:
                decisions[source, doc, line, target].append((repaired, i if len(current) > 1 else None))
    return {key: iter(items) for key, items in decisions.items()}


def check_marker_moves(moves, old_rows, new_rows, old_anchors, landings):
    """Resolve direct marker links and generated heading links independently."""
    conflicts = {}
    # A repaired link can use either address of the same destination. A marker
    # travelling with its section stays valid even when its heading changes.
    known = {row.marker for row in old_rows if row.marker}
    alternatives = {row.marker: row.heading.anchor for row in new_rows
                    if row.marker in known and row.heading.anchor in landings}
    for previous, landing, other in marker_conflicts(old_rows, new_rows):
        target = other.heading.anchor
        alternatives.pop(previous.marker, None)
        if target in landings:
            alternatives[previous.marker] = target
        if other.marker or target in landings:
            moves[previous.marker] = Move(previous.marker, other.marker or target,
                                          previous.marker_line, other.heading.line)
            conflicts[previous.marker] = ("marker_conflict", landing.marker_line)

        # An ordinary move follows the marker. Its original text disproves that
        # suggestion even if the text stayed put or has no safe new heading ID.
        anchor = previous.heading.anchor
        if anchor in old_anchors and other.marker:
            alternatives[anchor] = other.marker
        if anchor in old_anchors and anchor in landings:
            moves.pop(anchor, None)
            if target != anchor and target in landings:
                moves[anchor] = Move(anchor, target, previous.heading.line, other.heading.line)
                conflicts[anchor] = ("heading_marker_conflict", landings[anchor])
    return conflicts, alternatives


def review(before, after, *, explain=False, follow_edits=False, bookmarks=None,
           tracked_before=None, tracked_after=None, check_markers=False, allow_empty_base=False,
           resolve_path=None):
    before, after = before.resolve(), after.resolve()
    saved = read_bookmarks(bookmarks)
    old_count, previous, old_links = collect(before, saved, baseline=True, tracked=tracked_before,
                                             allow_empty=allow_empty_base, resolve_path=resolve_path)
    new_count, current, links = collect(after, saved, tracked=tracked_after, previous_links=old_links,
                                        resolve_path=resolve_path)
    introduced, cleared = compare_findings(previous, current, before=before, after=after)
    explain = explain or follow_edits or check_markers
    moves = {}
    alternatives = {}
    evidence = {}
    warnings = []
    shared = sorted(links.keys() & old_links.keys())
    candidates = set()
    for source, document, fragment in shared:
        if document not in moves:
            original = read_document(before, document)
            revised = read_document(after, document)
            if original == revised:
                moves[document] = {}
                continue
            old_rows, new_rows = ([], []) if check_markers else (None, None)
            first = index(original, evidence=old_rows)
            landings = {} if explain else None
            second = index(revised, heading_lines=landings, evidence=new_rows)
            matches = compare(first, second, follow_edits=follow_edits)
            moves[document] = {m.old_anchor: m for m in matches}
            conflicts = {}
            if check_markers:
                conflicts, alternatives[document] = check_marker_moves(
                    moves[document], old_rows, new_rows, first[0], landings)
            if explain:
                for anchor, move in moves[document].items():
                    if anchor in conflicts:
                        match, line = conflicts[anchor]
                    else:
                        match = "explicit_anchor" if move.stable_anchor else "exact_body"
                        line = landings[anchor]
                    evidence[document, anchor] = dict(
                        before_line=move.old_line, landing_line=line,
                        matched_line=move.new_line, match=match)
                    if move.matched_lines:
                        evidence[document, anchor].update(match="unchanged_lines",
                                                          matched_lines=move.matched_lines)
        if fragment in moves[document]:
            candidates.add((source, document))
    matched = (matched_links(before, after, old_links, links, moves, candidates, alternatives)
               if candidates else {})
    for source, document, fragment in shared:
        move = moves[document].get(fragment)
        if move:
            for line, target in links[source, document, fragment]:
                decisions = matched.get((source, document, line, target))
                position = None
                if decisions is not None:
                    repaired, position = next(decisions)
                    if repaired:
                        continue
                warning = dict(source=source, line=line, target=target, document=document,
                               suggested_anchor=move.stable_anchor or move.new_anchor)
                if position is not None:
                    warning["link_position"] = position
                if explain:
                    warning["evidence"] = evidence[document, fragment]
                warnings.append(warning)
    result = dict(schema_version=1, before_files=old_count, after_files=new_count,
                  previous_problems=len(previous), current_problems=len(current),
                  no_longer_reported=cleared, introduced=introduced,
                  possible_retargets=warnings)
    if saved:
        result["bookmark_count"] = len(saved)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    add_report_options(parser)
    args = parser.parse_args()
    if not args.before.is_dir() or not args.after.is_dir():
        parser.error("expected two project directories")
    try:
        result = review(args.before, args.after, explain=args.explain,
                        follow_edits=args.follow_edits, bookmarks=args.bookmarks,
                        check_markers=args.check_markers)
        write_html_report(result, args.html)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    return report_result(result, args.format, args.fail_on)


def add_report_options(parser):
    add_edit_option(parser)
    parser.add_argument("--check-markers", action="store_true",
                        help="check marker and heading links against the marker's original text")
    parser.add_argument("--bookmarks", type=Path, metavar="FILE",
                        help="also check one saved path#anchor per line against both versions")
    parser.add_argument("--explain", action="store_true",
                        help="show where each link landed before and after and why a move was suggested")
    parser.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    parser.add_argument("--html", type=Path, metavar="FILE",
                        help="also save a searchable offline comparison to a new .html file")
    parser.add_argument("--fail-on", choices=("all", "new", "never"), default="all",
                        help="exit 1 for all review warnings, only new problems, or neither")


def write_html_report(result, path):
    if path is None:
        return
    from dashboard import render_review

    write_html_page(render_review(result), path)


def write_html_page(page, path):
    if path.suffix.lower() != ".html":
        raise ReviewInputError("Choose a new .html filename for --html.")
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(page)
    except FileExistsError:
        raise ReviewInputError("The HTML report already exists. Choose a new filename.") from None
    except OSError:
        raise ReviewInputError("Cannot write the HTML report. Check the output folder and permissions.") from None


def finding_line(item):
    location = item["source"]
    if item["line"] is not None:
        location += f":{item['line']}"
    if "link_position" in item:
        location += f" (link {item['link_position']})"
    if "suggested_anchor" in item:
        message = f"{location}: check {item['target']} (review #{item['suggested_anchor']})"
        if "evidence" in item:
            e = item["evidence"]
            reason = "same explicit anchor" if e["match"] == "explicit_anchor" else "same section body"
            if e["match"] in ("marker_conflict", "heading_marker_conflict"):
                reason = "marker conflict, original text under heading"
            if e["match"] == "unchanged_lines":
                reason = f"{e['matched_lines']} unchanged lines in section starting"
            message += (f" [{item['document']} before line {e['before_line']}, "
                        f"now lands on line {e['landing_line']}, {reason} on line {e['matched_line']}]")
        return message
    message = f"{location}: {item['reason']} {item['target'] or ''}".rstrip()
    if "suggested_target" in item:
        message += f" (review {item['suggested_target']}, identical Markdown file)"
    return message


def summary_line(raw):
    # Keep even unusual filenames inside a single line of a backtick fence.
    line = display_text(raw[:500]).replace("`", r"\x60")
    return line[:497] + "..." if len(raw) > 500 or len(line) > 500 else line


def earlier_problems(result):
    """Summarize existing problems without disclosing their paths or targets."""
    introduced = len(result["introduced"])
    count = result.get("current_problems", introduced) - introduced
    return f"Earlier problems still present: {count}." if count > 0 else ""


def markdown_report(result):
    lines = ["## Documentation review", ""]
    if "base_commit" in result:
        label = "staged changes" if result.get("head_kind") == "index" else result["head_commit"][:12]
        origin = "empty tree" if result.get("base_kind") == "empty" else result["base_commit"][:12]
        lines.extend([f"Comparing {origin} to {label}", ""])
    lines.extend([f"Markdown files before: {result['before_files']}. After: {result['after_files']}. "
                  f"No longer reported: {result['no_longer_reported']}.", ""])
    if earlier := earlier_problems(result):
        lines.extend([earlier, ""])
    if "bookmark_count" in result:
        lines.extend([f"Saved bookmarks checked: {result['bookmark_count']}.", ""])
    for label, key in (("New problems", "introduced"), ("Possible section moves", "possible_retargets")):
        items = result[key]
        lines.extend([f"### {label} ({len(items)})", ""])
        if items:
            if key == "possible_retargets":
                lines.extend(["Check the suggested anchors against the intended instructions.", ""])
            if any(item.get("evidence", {}).get("match") == "marker_conflict" for item in items):
                lines.extend(["For marker conflicts, check whether to move the marker back with "
                              "its instructions so existing bookmarks keep working.", ""])
            lines.append("```text")
            lines.extend("- " + summary_line(finding_line(item)) for item in items[:50])
            lines.extend(["```", ""])
            if len(items) > 50:
                lines.extend([f"{len(items) - 50} more in this group. Use JSON for the full report.", ""])
    return "\n".join(lines)


def report_result(result, output_format, fail_on="all"):
    """Keep the report independent of the caller's exit policy."""
    if output_format == "json":
        print(json.dumps(result))
    elif output_format == "markdown":
        print_output(markdown_report(result))
    else:
        if "bookmark_count" in result:
            print(f"Saved bookmarks checked: {result['bookmark_count']}.")
        for group in ("introduced", "possible_retargets"):
            for item in result[group]:
                print_output(display_text(finding_line(item)))
        if earlier := earlier_problems(result):
            print(earlier)
        print(f"New problems: {len(result['introduced'])}. "
              f"No longer reported: {result['no_longer_reported']}. "
              f"Possible retargets: {len(result['possible_retargets'])}.")
    return review_exit_code(result, fail_on)


def review_exit_code(result, fail_on):
    return int(bool((fail_on != "never" and result["introduced"]) or
                    (fail_on == "all" and result["possible_retargets"])))


if __name__ == "__main__":
    sys.exit(main())
