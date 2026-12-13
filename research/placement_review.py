"""Replay the placement disagreements and check each against a second renderer."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess

import renderer_full as renderer
import sentinels as grid


def setup(source, api):
    renderer.API = api
    grid.initialize(source)


def select(number):
    # The saved report has no errors outside these strata. Verify that the
    # resulting discrepancy coordinates have the original SHA-256 signature.
    digest = sha256()
    mismatches = []
    for params in product(grid.STYLES, grid.WRAPPERS, ("four", "tab"),
                          ("after",), grid.SEPARATORS, grid.PATHS):
        text, target, _ = grid.document(number, *params)
        expected = bool(grid.reference(text)[target])
        actual = bool(grid.extract(text)[target])
        if actual != expected:
            digest.update((json.dumps(params) + "\n").encode())
            mismatches.append((params, text, target, actual))
    return digest.hexdigest(), mismatches


def replay(number):
    signature, mismatches = select(number)
    rows = []
    if mismatches:
        rendered = renderer.render_many([row[1] for row in mismatches])
        for (params, _, target, actual), output in zip(mismatches, rendered, strict=True):
            key = "pandoc_matches_checker" if actual == bool(output[target]) else "renderers_agree"
            rows.append((params, "extra" if actual else "missing", key))
    return number, signature, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    previous = json.loads(args.report.read_text(encoding="utf-8"))
    checker = sha256(Path(grid.check_links.__file__).read_bytes()).hexdigest()
    generator = sha256(Path(grid.__file__).read_bytes()).hexdigest()
    if (previous["checker"], previous["generator"]) != (checker, generator):
        parser.error("use the same checker and generator as the original placement run")
    api = json.loads(subprocess.check_output(
        ["pandoc", "--sandbox", "-f", "commonmark", "-t", "json"], input=b""))["pandoc-api-version"]
    engine = subprocess.check_output(["pandoc", "--version"], text=True).splitlines()[0]
    digest = sha256()
    outcomes = sha256()
    counts = Counter()
    by_type = {}
    by_wrapper = {}
    affected = Counter()
    samples = {}
    with Pool(args.jobs, setup, (raw.decode(), api)) as pool:
        for number, signature, rows in pool.imap(replay, range(1, 653)):
            digest.update(f"{number}:{signature}\n".encode())
            for params, kind, key in rows:
                counts[key] += 1
                affected[number] += 1
                by_type.setdefault(kind, Counter())[key] += 1
                by_wrapper.setdefault(params[1], Counter())[key] += 1
                samples.setdefault(key + "/" + params[1], [number, *params])
                outcomes.update((json.dumps([number, *params, kind, key]) + "\n").encode())
            if number % 64 == 0 or number == 652:
                print(number, dict(counts), flush=True)
    if digest.hexdigest() != previous["signature"]:
        raise ValueError("disagreement coordinates changed")
    for k in ("missing", "extra"):
        if sum(by_type.get(k, {}).values()) != previous["totals"][k]:
            raise ValueError(f"unexpected number of {k} paths")
    result = dict(checker=checker, generator=generator, pandoc=engine, signature=digest.hexdigest(),
                  outcomes=outcomes.hexdigest(), counts=counts, by_type=by_type, by_wrapper=by_wrapper,
                  affected_examples=len(affected), highest=affected.most_common(12), samples=samples)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
