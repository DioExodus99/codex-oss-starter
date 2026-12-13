"""Use another renderer to inspect disagreements, without voting on correctness."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess

import spec_pairs as grid
from spec_audit import Destinations, paths


def pandoc(text):
    run = subprocess.run(["pandoc", "--sandbox", "--from=commonmark", "--to=html"],
                         input=text, encoding="utf-8", capture_output=True, check=True, timeout=15)
    parser = Destinations()
    parser.feed(run.stdout)
    parser.close()
    return paths(parser.urls)


def classify(text):
    first = grid.reference(text)
    checker = grid.extract(text)
    if first == checker:
        return "not_reviewed"
    second = pandoc(text)
    if second == checker:
        return "pandoc_matches_checker"
    if second == first:
        return "renderers_agree"
    return "three_outputs"


def batch(job):
    seam, left = job
    rows = []
    for right, doc in grid.DOCS.items():
        text = grid.DOCS[left] + grid.SEPARATORS[seam] + doc
        key = classify(text)
        if key != "not_reviewed":
            rows.append((left, right, key))
    return seam, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    version = subprocess.check_output(["pandoc", "--version"], text=True).splitlines()[0]
    record = dict(pandoc=version, checker=sha256(Path(grid.check_links.__file__).read_bytes()).hexdigest(),
                  scores={})
    with Pool(args.jobs, grid.initialize, (raw.decode(),)) as pool:
        for seam in grid.SEPARATORS:
            counts = Counter()
            first = {}
            participants = {}
            digest = sha256()
            for _, rows in pool.imap(batch, product([seam], range(1, 653))):
                for i, j, key in rows:
                    digest.update(f"{i},{j},{key}\n".encode())
                    counts[key] += 1
                    participants.setdefault(key, Counter()).update({i, j})
                    if len(first.setdefault(key, [])) < 8:
                        first[key].append([i, j])
            record["scores"][seam] = dict(counts=counts, sample=first,
                top_ids={k: v.most_common(8) for k, v in participants.items()}, sha256=digest.hexdigest())
            print(seam, dict(counts), flush=True)
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)


if __name__ == "__main__":
    main()
