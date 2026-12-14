"""Review two local documentation trees for new problems and changed section links."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

from check_links import IGNORE, scan
from compare_sections import compare, index


def collect(root):
    """Index only links to sections in readable documents inside the scanned tree."""
    links = defaultdict(list)

    def visit(source, number, target):
        url = urlsplit(target)
        if url.netloc or url.scheme or not url.fragment:
            return
        path = unquote(url.path)
        parent = root if path.startswith("/") else source.parent
        dest = (parent / path.lstrip("/")).resolve() if path else source
        if not dest.is_relative_to(root) or dest.suffix.lower() != ".md" or not dest.is_file():
            return
        relative = dest.relative_to(root)
        if not IGNORE.isdisjoint(relative.parts):
            return
        key = (source.relative_to(root).as_posix(), relative.as_posix(), unquote(url.fragment))
        links[key].append((number, target))

    count, findings = scan(root, anchors=True, on_link=visit)
    if not count:
        raise ValueError(f"No Markdown files in {root}")
    return count, findings, links


def signature(finding):
    return finding.source, finding.reason, finding.target


def compare_findings(previous, current):
    """Return unmatched findings with multiplicity, ignoring source line shifts."""
    remaining = Counter(map(signature, previous))
    introduced = []
    for item in current:
        key = signature(item)
        if remaining[key]:
            remaining[key] -= 1
        else:
            introduced.append(item._asdict())
    return introduced, sum(remaining.values())


def load_index(root, document):
    path = (root / document).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Referenced document changed during review")
    return index(path.read_text(encoding="utf-8-sig"))


def source_contexts(root, links, candidates):
    """Match a unique link line within each source and destination file."""
    by_source = defaultdict(list)
    for (source, doc, anchor), refs in links.items():
        if (source, doc) in candidates:
            by_source[source].extend((doc, anchor, line, target) for line, target in refs)
    contexts = {}
    for source, refs in by_source.items():
        path = (root / source).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError("Link source changed during review")
        lines = path.read_text(encoding="utf-8-sig").split("\n")
        counts = Counter(line for _, _, line, _ in refs)
        for doc, anchor, line, target in refs:
            if counts[line] != 1 or line > len(lines):
                continue
            text = lines[line - 1]
            # Retain the whole line for a reference whose definition is elsewhere.
            if text.count(target) == 1:
                context = tuple(text.split(target, 1))
            else:
                context = (text,)
            key = source, doc, context
            contexts[key] = None if key in contexts else (anchor, line)
    return contexts


def repaired_links(before, after, old_links, links, moves, candidates):
    """Exclude only changes that follow a move supported by both snapshots."""
    old = source_contexts(before, old_links, candidates)
    new = source_contexts(after, links, candidates)
    repaired = set()
    for key, current in new.items():
        previous = old.get(key)
        if not previous or not current:
            continue
        source, doc, _ = key
        move = moves[doc].get(previous[0])
        if move and move.new_anchor == current[0]:
            repaired.add((source, doc, current[1]))
    return repaired


def review(before, after):
    before, after = before.resolve(), after.resolve()
    old_count, previous, old_links = collect(before)
    new_count, current, links = collect(after)
    introduced, cleared = compare_findings(previous, current)
    moves = {}
    warnings = []
    shared = sorted(links.keys() & old_links.keys())
    candidates = set()
    for source, document, fragment in shared:
        if document not in moves:
            first = load_index(before, document)
            second = load_index(after, document)
            moves[document] = {m.old_anchor: m for m in compare(first, second)}
        if fragment in moves[document]:
            candidates.add((source, document))
    repaired = repaired_links(before, after, old_links, links, moves, candidates)
    for source, document, fragment in shared:
        move = moves[document].get(fragment)
        if move:
            for line, target in links[source, document, fragment]:
                if (source, document, line) not in repaired:
                    warnings.append(dict(source=source, line=line, target=target,
                                         document=document,
                                         suggested_anchor=move.stable_anchor or move.new_anchor))
    return dict(schema_version=1, before_files=old_count, after_files=new_count,
                previous_problems=len(previous), current_problems=len(current),
                no_longer_reported=cleared, introduced=introduced,
                possible_retargets=warnings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args()
    if not args.before.is_dir() or not args.after.is_dir():
        parser.error("expected two project directories")
    try:
        result = review(args.before, args.after)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    return report_result(result, args.format)


def report_result(result, output_format):
    """Print the shared folder or Git review report and return its exit status."""
    if output_format == "json":
        print(json.dumps(result))
    else:
        for item in result["introduced"]:
            location = item["source"]
            if item["line"] is not None:
                location += f":{item['line']}"
            print(f"{location}: {item['reason']} {item['target'] or ''}".rstrip())
        for item in result["possible_retargets"]:
            print(f"{item['source']}:{item['line']}: check {item['target']} "
                  f"(review #{item['suggested_anchor']})")
        print(f"New problems: {len(result['introduced'])}. "
              f"No longer reported: {result['no_longer_reported']}. "
              f"Possible retargets: {len(result['possible_retargets'])}.")
    return int(bool(result["introduced"] or result["possible_retargets"]))


if __name__ == "__main__":
    sys.exit(main())
