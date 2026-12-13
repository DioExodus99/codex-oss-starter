"""Measure the effect of explicit names on moves with simultaneous edits."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json
from math import factorial
from multiprocessing import Pool
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_links
import compare_sections as detector

MODES = ("absent", "stable", "duplicate", "position", "switched", "deleted")


def document(order, mode, changed):
    blocks = []
    for pos, item in enumerate(order):
        label = item
        if mode == "position":
            label = pos
        elif mode == "switched" and changed and item in (0, 1):
            label = 1 - item
        elif mode == "duplicate":
            label = 0
        marker = f'<a name="topic-{label}"></a>\n'
        if mode == "absent" or (mode == "deleted" and changed and item == 0):
            marker = ""
        body = f"Step {item}." + (" Edited." if changed else "")
        blocks.append(f"## Setup\n\n{marker}{body}")
    return "\n\n".join(blocks)


def batch(job):
    n, prefix = job
    identity = tuple(range(n))
    anchors = tuple("setup" if not i else f"setup-{i}" for i in identity)
    original = {mode: detector.index(document(identity, mode, False)) for mode in MODES}
    result = {mode: Counter() for mode in MODES}
    for rest in permutations(i for i in identity if i not in prefix):
        order = prefix + rest
        # The subject stays with the instructions even if its label is wrong.
        moved = {(anchors[item], anchors[pos], f"topic-{item}")
                 for pos, item in enumerate(order) if item != pos}
        for mode in MODES:
            after = detector.index(document(order, mode, True))
            seen = {(m.old_anchor, m.new_anchor, m.stable_anchor)
                    for m in detector.compare(original[mode], after)}
            row = result[mode]
            row["versions"] += 1
            row["moved"] += len(moved)
            row["exact"] += len(seen & moved)
            row["false"] += len(seen - moved)
            row["missed"] += len(moved - seen)
            row["version_with_false"] += bool(seen - moved)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--maximum", type=int, default=6, choices=range(2, 11))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    files = [Path(m.__file__) for m in (check_links, detector)] + [Path(__file__)]
    report = dict(sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files}, by_size={})
    with Pool(args.jobs) as pool:
        for n in range(2, args.maximum + 1):
            totals = {mode: Counter() for mode in MODES}
            prefixes = permutations(range(n), max(1, n - 7))
            for count, rows in enumerate(pool.imap_unordered(batch, ((n, p) for p in prefixes)), 1):
                for mode, row in rows.items():
                    totals[mode].update(row)
                if count % 30 == 0:
                    print(n, count, totals["stable"]["versions"], flush=True)
            for row in totals.values():
                assert row["versions"] == factorial(n)
                assert row["moved"] == (n - 1) * factorial(n)
                assert row["moved"] == row["exact"] + row["missed"]
            report["by_size"][n] = totals
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)
            print(n, "complete", factorial(n), flush=True)


if __name__ == "__main__":
    main()
