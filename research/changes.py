"""Count improvements and regressions on a fixed grid of published pairs."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from multiprocessing import Pool
from pathlib import Path

import interactions
import spec_pairs as grid
from spec_audit import paths


def prepare(source, previous):
    grid.initialize(source)
    interactions.initialize(previous)


def batch(job):
    seam, left = job
    stats = Counter()
    examples = {}
    for right, text in grid.DOCS.items():
        joined = grid.DOCS[left] + grid.SEPARATORS[seam] + text
        want = grid.reference(joined)
        before = paths(url for _, url in interactions.BASE.targets(joined.splitlines()))
        after = grid.extract(joined)
        if before == want:
            key = "both" if after == want else "regression"
        else:
            key = "fixed" if after == want else "neither"
        stats[key] += 1
        stats["missing"] += sum((want - after).values())
        stats["extra"] += sum((after - want).values())
        if key in ("neither", "regression"):
            examples.setdefault(key, (left, right))
    return stats, examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    report = dict(old=sha256(args.previous.read_bytes()).hexdigest(),
                  new=sha256(Path(grid.check_links.__file__).read_bytes()).hexdigest(), scores={})
    with Pool(args.jobs, prepare, (raw.decode(), args.previous)) as pool:
        for seam in grid.SEPARATORS:
            total = Counter()
            first = {"neither": [], "regression": []}
            for counts, cases in pool.imap(batch, [(seam, i) for i in range(1, 653)]):
                total.update(counts)
                for key, example in cases.items():
                    if len(first[key]) < 12:
                        first[key].append(example)
            assert sum(total[k] for k in ("both", "fixed", "regression", "neither")) == 652**2
            report["scores"][seam] = dict(counts=total, examples=first)
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)
            print(seam, dict(total), flush=True)


if __name__ == "__main__":
    main()
