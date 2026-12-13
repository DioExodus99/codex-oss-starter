"""Compare two placement grids by discrepancy coordinates, including embeds."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess

import interactions
from media_test import grid, renderer, presence, setup, MD
from spec_audit import paths


def initialize(source, api, older):
    setup(source, api)
    interactions.initialize(older)


def paired(number):
    digests = [sha256(), sha256()]
    differences = []
    for params in product(grid.STYLES, grid.WRAPPERS, ("four", "tab"),
                          ("after",), grid.SEPARATORS, grid.PATHS):
        text, target, _ = grid.document(number, *params)
        expected = bool(grid.reference(text)[target])
        before = bool(paths(u for _, u in interactions.BASE.targets(text.splitlines()))[target])
        after = bool(grid.extract(text)[target])
        for digest, value in zip(digests, (before, after)):
            if value != expected:
                digest.update((json.dumps(params) + "\n").encode())
        if before != expected or after != expected:
            differences.append((params, text, target, before, after))
    stats = Counter()
    changes = Counter()
    if differences:
        html = renderer.render_html([row[1] for row in differences])
        for (_, text, target, before, after), result in zip(differences, html, strict=True):
            _, first = presence(MD.render(text), target)
            _, second = presence(result, target)
            if first != second:
                label = "split_unchanged" if before == after else "split_changed"
            elif before == after:
                label = "both_right" if first == before else "both_wrong"
            else:
                label = "fixed" if first == after else "regression"
            stats[label] += 1
            if before != after:
                changes["added" if after else "removed"] += 1
    return number, [d.hexdigest() for d in digests], stats, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    api = json.loads(subprocess.check_output(
        ["pandoc", "--sandbox", "-f", "commonmark", "-t", "json"], input=b""))["pandoc-api-version"]
    reports = [json.loads(p.read_text(encoding="utf-8")) for p in (args.before, args.after)]
    generator = sha256(Path(grid.__file__).read_bytes()).hexdigest()
    for report, path in zip(reports, (args.previous, Path(grid.check_links.__file__))):
        if report["checker"] != sha256(path.read_bytes()).hexdigest() or report["generator"] != generator:
            parser.error("use the recorded checker and generator revisions")
    digests = [sha256(), sha256()]
    totals = Counter()
    changed = {}
    with Pool(args.jobs, initialize, (raw.decode(), api, args.previous)) as pool:
        for n, signatures, row, changes in pool.imap(paired, range(1, 653)):
            for digest, signature in zip(digests, signatures):
                digest.update(f"{n}:{signature}\n".encode())
            totals.update(row)
            if changes:
                changed[n] = changes
            if n % 64 == 0 or n == 652:
                print(n, dict(totals), flush=True)
    for digest, report in zip(digests, reports):
        if digest.hexdigest() != report["signature"]:
            raise ValueError("selection does not cover the full discrepancy set")
    record = dict(signatures=[d.hexdigest() for d in digests], counts=totals, changed=changed)
    args.output.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
