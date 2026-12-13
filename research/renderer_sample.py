"""Evaluate both renderers before conditioning on disagreement."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from multiprocessing import Pool
from pathlib import Path
from random import Random
import subprocess

from renderer_review import pandoc, grid
from spec_audit import examples, Destinations, paths


def classify(expected, other, checked):
    if expected == other:
        return "all_agree" if expected == checked else "checker_only_differs"
    if checked == expected:
        return "only_pandoc_differs"
    if checked == other:
        return "only_markdown_it_differs"
    return "three_outputs"


def solo(example):
    i, text, html = example
    parser = Destinations()
    parser.feed(html)
    parser.close()
    want = paths(parser.urls)
    return i, dict(checker=grid.extract(text) == want,
                   pandoc=pandoc(text) == want, markdown_it=grid.reference(text) == want)


def batch(job):
    left, seam = job
    # One stratum per left example and separator. Sample right IDs before reading outputs.
    rng = Random(f"paired-renderers-v1/{left}/{seam}")
    result = []
    for right in rng.sample(range(1, 653), 8):
        text = grid.DOCS[left] + grid.SEPARATORS[seam] + grid.DOCS[right]
        first = grid.reference(text)
        second = pandoc(text)
        checker = grid.extract(text)
        key = classify(first, second, checker)
        result.append((left, right, key, bool(first or second)))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    source = raw.decode()
    version = subprocess.check_output(["pandoc", "--version"], text=True).splitlines()[0]
    record = dict(pandoc=version, checker=sha256(Path(grid.check_links.__file__).read_bytes()).hexdigest(),
                  solo_errors={"checker": [], "markdown_it": [], "pandoc": []}, scores={})
    with Pool(args.jobs, grid.initialize, (source,)) as pool:
        for i, scores in pool.imap(solo, examples(source)):
            for engine, match in scores.items():
                if not match:
                    record["solo_errors"][engine].append(i)
        print("solo", {key: len(v) for key, v in record["solo_errors"].items()}, flush=True)
        for seam in grid.SEPARATORS:
            counts = Counter()
            with_path = Counter()
            sample = {}
            digest = sha256()
            jobs = ((i, seam) for i in range(1, 653))
            for rows in pool.imap(batch, jobs):
                for left, right, key, positive in rows:
                    digest.update(f"{left},{right},{key},{positive}\n".encode())
                    counts[key] += 1
                    if positive:
                        with_path[key] += 1
                    if key != "all_agree" and len(sample.setdefault(key, [])) < 12:
                        sample[key].append([left, right])
            assert sum(counts.values()) == 652 * 8
            record["scores"][seam] = dict(counts=counts, with_path=with_path,
                                           examples=sample, sha256=digest.hexdigest())
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)
            print(seam, dict(counts), flush=True)


if __name__ == "__main__":
    main()
