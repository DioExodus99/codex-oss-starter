"""Repeat the same link label under source headings, including ambiguous controls."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import permutations, product
import json
from math import factorial
from multiprocessing import Pool
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_docs


MODES = ("plain", "distinct", "reordered", "repeated", "renamed", "setext", "html")


def slug(i):
    return "setup" if not i else f"setup-{i}"


def guide(order):
    return "\n\n".join(f"## Setup\n\nInstruction {i}." for i in order)


def source(mode, targets, changed):
    lines, numbers = [], {}
    items = list(targets.items())
    if mode == "reordered" and changed:
        items.reverse()
    for topic, address in items:
        title = "Topic" if mode == "repeated" else f"Topic {topic}"
        if mode == "renamed" and changed:
            title += " changed"
        if mode == "setext":
            lines.extend([title, "=========", ""])
        elif mode != "plain":
            lines.extend([f"## {title}", ""])
        link = f"guide.md#{slug(address)}"
        numbers[topic] = len(lines) + 1
        markup = f'<a href="{link}">Read</a>' if mode == "html" else f"[Read]({link})"
        lines.extend([markup, ""])
    return "\n".join(lines), numbers


def batch(job):
    mode, n, first = job
    ids = tuple(range(n))
    totals = Counter()
    with TemporaryDirectory() as directory:
        old, new = (Path(directory) / p for p in ("old", "new"))
        old.mkdir()
        new.mkdir()
        (old / "guide.md").write_text(guide(ids), encoding="utf-8")
        for rest in permutations(i for i in ids if i != first):
            order = (first,) + rest
            (new / "guide.md").write_text(guide(order), encoding="utf-8")
            for flags in product(range(3), repeat=n):
                before = {i: i for i in ids if flags[i]}
                if not before:
                    continue
                after = {i: i if flags[i] == 1 else order.index(i) for i in before}
                original, _ = source(mode, before, False)
                revised, numbers = source(mode, after, True)
                (old / "index.md").write_text(original, encoding="utf-8")
                (new / "index.md").write_text(revised, encoding="utf-8")
                result = review_docs.review(old, new)
                assert result["current_problems"] == result["previous_problems"] == 0
                expected = {(numbers[i], slug(order.index(i))) for i, address in after.items()
                            if order[address] != i}
                found = {(m["line"], m["suggested_anchor"]) for m in result["possible_retargets"]}
                assert len(found) == len(result["possible_retargets"])
                totals.update(reviews=1, stale=len(expected), correct=len(found & expected),
                              missed=len(expected - found), false=len(found - expected),
                              clean_with_alert=int(not expected and bool(found)))
    return mode, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=3, choices=range(2, 6))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    n = args.size
    results = {mode: Counter() for mode in MODES}
    with Pool(args.jobs) as pool:
        for mode, counts in pool.imap_unordered(batch, product(MODES, [n], range(n))):
            results[mode].update(counts)
    for row in results.values():
        assert row["reviews"] == factorial(n) * (3**n - 1)
        assert row["stale"] == factorial(n) * (n-1) * 3**(n-1)
    root = Path(__file__).resolve().parents[1]
    paths = [root / name for name in ("check_links.py", "compare_sections.py", "review_docs.py")]
    paths.append(Path(__file__))
    print(json.dumps(dict(size=n, scores=results,
                          sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in paths}),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
