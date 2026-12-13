"""Compare two independent renders and the checker on every two-example join."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from multiprocessing import Pool
from pathlib import Path
from random import Random
import subprocess

from renderer_sample import classify
from renderer_review import grid, pandoc
from spec_audit import Destinations, examples, paths

FILTER = Path(__file__).with_name("batch.lua")
API = None


def initialize(source, api):
    global API
    API = api
    grid.initialize(source)


def render_html(texts):
    blocks = [{"t": "CodeBlock", "c": [[str(i), [], []], text]} for i, text in enumerate(texts)]
    data = {"pandoc-api-version": API, "meta": {}, "blocks": blocks}
    result = subprocess.run(
        ["pandoc", "--sandbox", "--from=json", "--to=json", f"--lua-filter={FILTER}"],
        input=json.dumps(data), encoding="utf-8", capture_output=True, check=True, timeout=120)
    output = json.loads(result.stdout)["blocks"]
    if len(output) != len(texts):
        raise ValueError("batch size changed")
    for i, block in enumerate(output):
        if block["t"] != "CodeBlock" or block["c"][0][0] != str(i):
            raise ValueError("page order changed")
        yield block["c"][1]


def render_many(texts):
    for html in render_html(texts):
        parser = Destinations()
        parser.feed(html)
        parser.close()
        yield paths(parser.urls)


def batch(job):
    left, seam = job
    prefix = grid.DOCS[left] + grid.SEPARATORS[seam]
    texts = [prefix + grid.DOCS[i] for i in range(1, 653)]
    sample = set(Random(f"paired-renderers-v1/{left}/{seam}").sample(range(1, 653), 8))
    result = []
    for right, (text, second) in enumerate(zip(texts, render_many(texts), strict=True), 1):
        first = grid.reference(text)
        checker = grid.extract(text)
        key = classify(first, second, checker)
        result.append((right, key, bool(first or second), right in sample))
    return left, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--limit", type=int, default=652)
    args = parser.parse_args()
    if not 1 <= args.limit <= 652 or args.jobs < 1:
        parser.error("check limit and jobs")
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    source = raw.decode()
    version = subprocess.check_output(["pandoc", "--version"], text=True).splitlines()[0]
    api = json.loads(subprocess.check_output(
        ["pandoc", "--sandbox", "-f", "commonmark", "-t", "json"], input=b""))["pandoc-api-version"]
    initialize(source, api)
    record = dict(pandoc=version, checker=sha256(Path(grid.check_links.__file__).read_bytes()).hexdigest(),
                  filter_sha256=sha256(FILTER.read_bytes()).hexdigest(), left_examples=args.limit,
                  comparisons_to_cli=0, scores={})
    # Before the full pass, verify the transport against individual CLI runs.
    solo = [doc for _, doc, _ in examples(source)]
    with Pool(args.jobs, initialize, (source, api)) as pool:
        for i, (single, grouped) in enumerate(zip(pool.imap(pandoc, solo), render_many(solo), strict=True), 1):
            if single != grouped:
                raise ValueError(f"transport mismatch on example {i}")
            record["comparisons_to_cli"] += 1
        print("CLI checks", record["comparisons_to_cli"], flush=True)
        for seam in grid.SEPARATORS:
            counts, positive, subset = Counter(), Counter(), Counter()
            first = {}
            digest = sha256()
            jobs = ((i, seam) for i in range(1, args.limit + 1))
            for left, rows in pool.imap(batch, jobs):
                for right, key, present, sampled in rows:
                    counts[key] += 1
                    if present:
                        positive[key] += 1
                    if sampled:
                        subset[key] += 1
                    if key != "all_agree" and len(first.setdefault(key, [])) < 10:
                        first[key].append([left, right])
                    digest.update(f"{left},{right},{key},{present}\n".encode())
                if left % 64 == 0 or left == args.limit:
                    print(seam, left, dict(counts), flush=True)
            assert sum(counts.values()) == args.limit * 652
            assert sum(subset.values()) == args.limit * 8
            record["scores"][seam] = dict(counts=counts, with_path=positive, sampled=subset,
                                          examples=first, sha256=digest.hexdigest())
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)


if __name__ == "__main__":
    main()
