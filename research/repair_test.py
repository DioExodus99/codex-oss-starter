"""Does the reviewer recognize links a maintainer has already repaired?"""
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
import check_links
import compare_sections
import review_docs

STYLES = ("inline", "html", "reference", "named")
CONTEXTS = ("distinct", "generic", "reverse")


def guide(order, named, edited):
    blocks = []
    for i in order:
        marker = f'<a name="topic-{i}"></a>\n' if named else ""
        suffix = " Revised." if named and edited else ""
        blocks.append(f"## Setup\n\n{marker}Instruction {i}.{suffix}")
    return "\n\n".join(blocks)


def slug(i):
    return "setup" if not i else f"setup-{i}"


def source(style, context, destinations, changed):
    lines = []
    definitions = []
    numbers = {}
    if changed:
        lines.extend(["# Guide", ""])
    subjects = list(destinations)
    if context == "reverse" and changed:
        subjects.reverse()
    for i in subjects:
        label = "Read" if context == "generic" else f"Read topic {i}"
        path = f"guide.md#{slug(destinations[i])}"
        numbers[i] = len(lines) + 1
        if style == "html":
            link = f'<a href="{path}">{label}</a>'
        elif style == "reference":
            link = f"[{label}][r{i}]"
            definitions.append(f"[r{i}]: {path}")
        else:
            link = f"[{label}]({path})"
        lines.extend([link, ""])
    return "\n".join(lines + definitions), numbers


def batch(job):
    style, context, n, first = job
    ids = tuple(range(n))
    named = style == "named"
    result = Counter()
    with TemporaryDirectory() as folder:
        old, new = [Path(folder) / name for name in ("old", "new")]
        old.mkdir()
        new.mkdir()
        (old / "guide.md").write_text(guide(ids, named, False), encoding="utf-8")
        for rest in permutations(i for i in ids if i != first):
            order = (first,) + rest
            (new / "guide.md").write_text(guide(order, named, True), encoding="utf-8")
            for flags in product(range(3), repeat=n):
                before = {i: i for i in ids if flags[i]}
                if not before:
                    continue
                after = {i: i if flags[i] == 1 else order.index(i) for i in before}
                original, _ = source(style, context, before, False)
                revised, numbers = source(style, context, after, True)
                (old / "index.md").write_text(original, encoding="utf-8")
                (new / "index.md").write_text(revised, encoding="utf-8")
                report = review_docs.review(old, new)
                assert report["previous_problems"] == report["current_problems"] == 0
                expected = {(numbers[i], f"topic-{i}" if named else slug(order.index(i)))
                            for i, destination in after.items() if order[destination] != i}
                actual = {(m["line"], m["suggested_anchor"]) for m in report["possible_retargets"]}
                assert len(actual) == len(report["possible_retargets"])
                result["reviews"] += 1
                result["stale"] += len(expected)
                result["repaired"] += sum(after[i] != i for i in before)
                result["correct"] += len(actual & expected)
                result["false"] += len(actual - expected)
                result["missed"] += len(expected - actual)
                result["clean_with_alert"] += not expected and bool(actual)
    return style, context, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", type=int, default=3, choices=range(2, 6))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    files = [Path(m.__file__) for m in (check_links, compare_sections, review_docs)] + [Path(__file__)]
    report = dict(sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files},
                  size=args.size, scores={})
    with Pool(args.jobs) as pool:
        jobs = product(STYLES, CONTEXTS, [args.size], range(args.size))
        for style, context, result in pool.imap(batch, jobs):
            row = report["scores"].setdefault(f"{style}/{context}", Counter())
            row.update(result)
            print(style, context, dict(row), flush=True)
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)
    for row in report["scores"].values():
        assert row["reviews"] == factorial(args.size) * (3**args.size - 1)
        assert row["stale"] == row["repaired"] == (args.size-1)*factorial(args.size)*3**(args.size-1)


if __name__ == "__main__":
    main()
