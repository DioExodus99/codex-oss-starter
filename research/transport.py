"""Check the sensitivity of selected join families to the renderer entry point."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess

import renderer_full as engine

# Chosen after inspecting the stored examples. Case 162 is an HTML control.
RIGHT = (21, 31, 162, 195, 211, 642, 643)


def batch(job):
    seam, right = job
    suffix = engine.grid.SEPARATORS[seam] + engine.grid.DOCS[right]
    docs = [engine.grid.DOCS[i] + suffix for i in range(1, 653)]
    plain = engine.render_many(docs)
    terminated = engine.render_many([doc + "\n" for doc in docs])
    counts = Counter()
    changes = []
    for left, (text, raw, padded) in enumerate(zip(docs, plain, terminated, strict=True), 1):
        direct = engine.pandoc(text)
        checker = engine.grid.extract(text)
        other = engine.grid.reference(text)
        counts["trials"] += 1
        counts["lua_vs_cli"] += raw != direct
        counts["terminated_vs_cli"] += padded != direct
        counts["lua_only_differs"] += checker == other != raw
        counts["cli_only_differs"] += checker == other != direct
        counts["lua_matches_checker_only"] += raw == checker != other
        counts["cli_matches_checker_only"] += direct == checker != other
        if raw != direct or padded != direct:
            changes.append([left, right, raw == direct, padded == direct])
    return seam, right, counts, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    api = json.loads(subprocess.check_output(
        ["pandoc", "--sandbox", "-f", "commonmark", "-t", "json"], input=b""))["pandoc-api-version"]
    version = subprocess.check_output(["pandoc", "--version"], text=True).splitlines()[0]
    report = dict(pandoc=version, checker=sha256(Path(engine.grid.check_links.__file__).read_bytes()).hexdigest(),
                  right=RIGHT, totals=Counter(), scores={}, differing={})
    with Pool(args.jobs, engine.initialize, (raw.decode(), api)) as pool:
        for seam, right, counts, changes in pool.imap(batch, product(engine.grid.SEPARATORS, RIGHT)):
            report["totals"].update(counts)
            report["scores"].setdefault(seam, Counter()).update(counts)
            if changes:
                report["differing"].setdefault(seam, []).extend(changes)
            print(seam, right, dict(report["totals"]), flush=True)
    assert report["totals"]["trials"] == len(RIGHT) * 652 * 4
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
