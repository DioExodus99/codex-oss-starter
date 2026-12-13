"""Vary the boundary between a reference definition and an indented link."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess

import interactions
import renderer_full as renderer
from spec_pairs import check_links, extract, reference

STARTS = {
    "definition": "[a]: target.md",
    "title": '[a]: target.md "Guide"',
    "two": "[a]: target.md\n[b]: elsewhere.md",
    "wrapped": "[a]:\n target.md",
    "paragraph": "Some ordinary text.",
    "heading": "## Title",
    "blank": "",
}
DEPTHS = (0, 1, 2, 3)
GAPS = ("\n", "\n\n", "\n\n\n")
PADS = ("", " ", "  ", "   ", "    ", "     ", "        ", "\t", " \t", "\t\t")
PREFIXES = ("", "> ", "> > ", ">", "- ", "# ")
LINKS = ("[read](probe.md)", "![read](probe.png)", '<a href="probe.md">read</a>',
         "[read](<probe.md>)", "[read](probe.md 'book')", "[read][p]\n\n[p]: probe.md")


def cases():
    for params in product(STARTS, DEPTHS, GAPS, PADS, PREFIXES, range(len(LINKS))):
        start, depth, gap, pad, prefix, style = params
        before = "\n".join("> " * depth + line for line in STARTS[start].split("\n"))
        doc = before + gap + pad + prefix + LINKS[style]
        yield params, doc, "probe.png" if style == 1 else "probe.md"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    interactions.initialize(args.previous)
    renderer.API = json.loads(subprocess.check_output(
        ["pandoc", "--sandbox", "-f", "commonmark", "-t", "json"], input=b""))["pandoc-api-version"]
    rows = list(cases())
    scores = Counter()
    by_start = {}
    first = {}
    signature = sha256()
    for offset in range(0, len(rows), 512):
        chunk = rows[offset:offset+512]
        second = renderer.render_many([text for _, text, _ in chunk])
        for (params, text, target), other in zip(chunk, second, strict=True):
            a = bool(reference(text)[target])
            b = bool(other[target])
            old = any(u == target for _, u in interactions.BASE.targets(text.splitlines()))
            new = bool(extract(text)[target])
            if a != b:
                key = "split_changed" if old != new else "split_same"
            elif old == new:
                key = "both_right" if a == old else "both_wrong"
            else:
                key = "fixed" if a == new else "regression"
            scores[key] += 1
            by_start.setdefault(params[0], Counter())[key] += 1
            first.setdefault(key, params)
            signature.update((json.dumps([params, a, b, old, new]) + "\n").encode())
        if offset % 8192 == 0:
            print(offset, dict(scores), flush=True)
    assert sum(scores.values()) == 7 * 4 * 3 * 10 * 6 * 6
    report = dict(previous=sha256(args.previous.read_bytes()).hexdigest(),
                  checker=sha256(Path(check_links.__file__).read_bytes()).hexdigest(),
                  generator=sha256(Path(__file__).read_bytes()).hexdigest(),
                  counts=scores, by_start=by_start, first=first, signature=signature.hexdigest())
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
