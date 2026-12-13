"""Test whether two correctly parsed fragments still work when joined."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
from random import Random
from urllib.parse import urlsplit, unquote

from benchmark import check_links, reference
import interactions as suite

SEAMS = {"adjacent": "", "space": " ", "newline": "\n", "blank": "\n\n"}


def files(targets):
    """Count normalized local path occurrences, ignoring order, anchors and queries."""
    paths = Counter()
    for dest in targets:
        url = urlsplit(dest)
        if url.path and not url.scheme and not url.netloc:
            paths[unquote(url.path)] += 1
    return paths


def outcome(old, new):
    if old:
        return "both" if new else "lost"
    return "fixed" if new else "neither"


def trial(left, right, seam):
    joined = left + SEAMS[seam] + right
    docs = (left, right, joined)
    want = [reference(s) for s in docs]
    old = [suite.result(suite.BASE, s) for s in docs]
    new = [suite.result(check_links, s) for s in docs]
    result = Counter(trials=1)
    isolated = want[0] + want[1]
    if isolated != want[2]:
        result["changed_meaning"] += 1
    result["strict_" + outcome(old[2] == want[2], new[2] == want[2])] += 1
    actual = files(want[2])
    first = files(old[2])
    second = files(new[2])
    result["paths_" + outcome(first == actual, second == actual)] += 1
    if new[:2] == want[:2]:
        result["both_parts_correct"] += 1
        if new[2] != want[2]:
            result["join_error"] += 1
            if actual != second:
                result["join_path_error"] += 1
    if actual != second:
        missing, extra = actual - second, second - actual
        result["missing_occurrences"] += sum(missing.values())
        result["extra_occurrences"] += sum(extra.values())
        tag = "lost" if first == actual else "shared"
        return result, (tag, [left, right, want[2], old[2], new[2]])
    return result, None


def batch(job):
    seed, left_family, seam, count = job
    stats = Counter()
    by_pair = {}
    examples = {}
    for right_family in suite.FAMILIES:
        rng = Random(f"join/{seed}/{seam}/{left_family}/{right_family}")
        errors = 0
        for _ in range(count):
            left = rng.choice(suite.documents(left_family, rng))
            right = rng.choice(suite.documents(right_family, rng))
            # Sometimes remove the generic padding at the seam, so the two
            # constructs themselves touch even when the generator adds prose.
            if rng.getrandbits(1):
                for suffix in ("\n\n[end](last)", "\n\n`example`", "\n\n---"):
                    left = left.removesuffix(suffix)
                for prefix in ("intro\n\n", "## Chapter\n\n", "[first](start)\n\n"):
                    right = right.removeprefix(prefix)
            row, case = trial(left, right, seam)
            stats.update(row)
            if case:
                errors += 1
                kind, sample = case
                key = (kind, left_family)
                if key not in examples or len(str(sample)) < len(str(examples[key][-1])):
                    examples[key] = [seam, right_family, sample]
        by_pair[left_family, right_family] = errors
    return seam, stats, by_pair, examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--per-cell", type=int, default=2)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if min(args.rounds, args.per_cell, args.jobs) < 1:
        parser.error("counts must be positive")
    totals = {key: Counter() for key in SEAMS}
    matrix = Counter()
    cases = {}
    hashes = {key: sha256(Path(path).read_bytes()).hexdigest() for key, path in
              (("baseline", args.baseline), ("candidate", check_links.__file__),
               ("generator", suite.__file__), ("composition", __file__))}
    with Pool(args.jobs, suite.initialize, (args.baseline,)) as pool:
        for iteration in range(args.rounds):
            seed = args.first + iteration
            jobs = product([seed], suite.FAMILIES, SEAMS, [args.per_cell])
            for seam, row, by_pair, examples in pool.imap(batch, jobs):
                totals[seam].update(row)
                matrix.update(by_pair)
                for key, sample in examples.items():
                    if key not in cases or len(str(sample[-1])) < len(str(cases[key][-1])):
                        cases[key] = sample
            report = dict(sha256=hashes, first=args.first, rounds=iteration+1,
                          per_cell=args.per_cell, scores=totals, families=suite.FAMILIES,
                          path_errors=[[matrix[l, r] for r in suite.FAMILIES] for l in suite.FAMILIES],
                          examples={k + "/" + f: v for (k, f), v in sorted(cases.items())})
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)
            print(iteration+1, sum(r["trials"] for r in totals.values()), flush=True)


if __name__ == "__main__":
    main()
