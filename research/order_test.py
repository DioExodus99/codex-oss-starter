"""Exhaustive section permutations with known identities and body mutations."""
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

MODES = ("same", "styled", "unique", "first_edit", "all_edited", "indistinguishable")


def document(order, mode, changed):
    blocks = []
    for item in order:
        heading = "Setup"
        if mode == "unique":
            heading += f" {item}"
        elif mode == "styled":
            heading = ("Setup!", "SETUP?", "Setup.", "setup")[item % 4]
        body = "Identical" if mode == "indistinguishable" else f"Step number {item}."
        if changed and (mode == "all_edited" or (mode == "first_edit" and item == 0)):
            body += " Edited."
        blocks.append(f"## {heading}\n\n{body}")
    return "\n\n".join(blocks)


def batch(job):
    n, prefix = job
    identity = tuple(range(n))
    anchors = tuple("setup" if not i else f"setup-{i}" for i in identity)
    original = {mode: detector.index(document(identity, mode, False)) for mode in MODES}
    result = {mode: Counter() for mode in MODES}
    for rest in permutations(i for i in identity if i not in prefix):
        order = prefix + rest
        # Ground truth comes from object IDs and the permutation, independent of body text.
        moved = {(anchors[item], anchors[position]) for position, item in enumerate(order)
                 if item != position}
        for mode in MODES:
            after = detector.index(document(order, mode, True))
            seen = {(m.old_anchor, m.new_anchor) for m in detector.compare(original[mode], after)}
            expected = set() if mode == "unique" else moved
            stats = result[mode]
            stats["versions"] += 1
            stats["moved"] += len(expected)
            stats["detected"] += len(expected & seen)
            stats["false_alerts"] += len(seen - expected)
            stats["missed"] += len(expected - seen)
            stats["anchor_set_changed"] += original[mode][0] != after[0]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--maximum", type=int, default=7, choices=range(2, 11))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    report = dict(sha256={p.__name__: sha256(Path(p.__file__).read_bytes()).hexdigest()
                          for p in (check_links, detector)}, by_size={})
    with Pool(args.jobs) as pool:
        for n in range(2, args.maximum + 1):
            totals = {mode: Counter() for mode in MODES}
            prefixes = permutations(range(n), max(1, n - 7))
            for count, rows in enumerate(pool.imap_unordered(batch, ((n, p) for p in prefixes)), 1):
                for mode, row in rows.items():
                    totals[mode].update(row)
                if count % 30 == 0:
                    print(n, count, totals["same"]["versions"], flush=True)
            for mode, values in totals.items():
                assert values["versions"] == factorial(n)
                assert values["moved"] == (0 if mode == "unique" else (n-1)*factorial(n))
            report["by_size"][n] = totals
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)
            print(n, "complete", factorial(n), flush=True)


if __name__ == "__main__":
    main()
