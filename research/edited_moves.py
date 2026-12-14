"""Score moved, lightly edited Markdown sections against known synthetic identities."""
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


MODES = ("unchanged", "replace", "insert", "delete", "rewrite", "shared",
         "split", "reverse", "explicit", "conflict", "misleading")


def document(order, mode, changed):
    blocks = []
    for position, topic in enumerate(order):
        # In the misleading control, two lines travel as a pair independently
        # of the final sentence which defines the true topic. Topic IDs stay put.
        owner = position if mode in ("misleading", "conflict") else topic
        a = f"Open the workspace for project {topic}."
        b = f"Choose the profile for project {topic}."
        c = f"Complete the task for topic {owner}."
        marker = f'<a id="topic-{topic}"></a>'
        if mode == "misleading" and changed:
            c += " Revised."
        if mode == "shared":
            a, b = "Open the common workspace.", "Choose the default profile."
        if mode == "split" and changed:
            c = f"Complete the task for topic {(topic + 1) % len(order)}."
        if mode == "explicit":
            body = [marker, c + (" Revised." if changed else "")]
        elif mode == "insert":
            body = [a, b, c] if changed else [a, b]
        elif mode == "delete":
            body = [a, b] if changed else [a, b, c]
        elif mode == "reverse" and changed:
            body = [b, a, c]
        elif mode == "rewrite" and changed:
            body = [line + " Edited." for line in (a, b, c)]
        elif mode in ("replace", "shared") and changed:
            body = [a, b + " Revised.", c]
        else:
            body = [a, b, c]
        blocks.append("## Setup\n" + "\n".join(body))
    return "\n\n".join(blocks)


def batch(job):
    n, prefix = job
    ids = tuple(range(n))
    names = ["setup" if not i else f"setup-{i}" for i in ids]
    original = {mode: detector.index(document(ids, mode, False)) for mode in MODES}
    totals = {mode: Counter() for mode in MODES}
    for rest in permutations(i for i in ids if i not in prefix):
        order = prefix + rest
        moves = {(names[t], names[p]) for p, t in enumerate(order) if p != t}
        for mode in MODES:
            revised = detector.index(document(order, mode, True))
            expected = set() if mode in ("misleading", "conflict") else moves
            totals[mode].update(reviews=1, moves=len(expected))
            for option in (False, True):
                label = "opt_in" if option else "default"
                found = list(detector.compare(original[mode], revised, follow_edits=option))
                actual = {(m.old_anchor, m.new_anchor) for m in found}
                assert len(actual) == len(found)
                for key, entries in (("correct", actual & expected), ("false", actual - expected),
                                     ("missed", expected - actual)):
                    totals[mode][f"{label}_{key}"] += len(entries)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, choices=range(2, 10), default=4)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    n = args.size
    totals = {mode: Counter() for mode in MODES}
    jobs = ((n, p) for p in permutations(range(n), min(2, n - 1)))
    with Pool(args.jobs) as pool:
        for rows in pool.imap_unordered(batch, jobs):
            for mode in MODES:
                totals[mode].update(rows[mode])
    for mode, row in totals.items():
        assert row["reviews"] == factorial(n)
        assert row["moves"] == (0 if mode in ("misleading", "conflict") else (n-1)*factorial(n))
    paths = [Path(m.__file__) for m in (check_links, detector)] + [Path(__file__)]
    print(json.dumps(dict(size=n, sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in paths},
                          scores=totals), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
