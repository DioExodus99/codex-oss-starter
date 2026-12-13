"""Measure whether a known local path survives at a document boundary."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
from urllib.parse import unquote

from spec_pairs import SEPARATORS, extract, reference
from spec_audit import check_links, examples

# All are distinct from paths in the source. Check literal path equality, even
# when joining text would make a path grow an extra character.
PATHS = ("sentinel-73.md", "docs/sentinel%2073.md", "sentinel(73).md", "δ/sentinel-73.md")
STYLES = {
    "link": "[manual]({})", "image": "![sample]({})",
    "titled": "[more]({} 'details')", "angle": "[see](<{}>)",
    "html": '<a href="{}">guide</a>', "html_image": '<img src="{}">',
    "reference": "[read][key73]\n\n[key73]: {}", "shortcut": "[key73]\n\n[key73]: {}",
}
WRAPPERS = {
    "bare": "{}", "prose": "See {} for details.",
    "heading": "## {}", "quote": "> {}", "list": "- {}",
    "bold": "**{}**", "inline_code": "read `{}` here",
    "fence": "```md\n{}\n```", "comment": "<!-- {} -->",
    "details": "<details>\n{}\n</details>",
    "nested_quote": "> > {}", "list_fence": "- ~~~\n  {}\n  ~~~",
}
INDENTS = {"none": "", "two": "  ", "four": "    ", "tab": "\t"}
SIDES = ("before", "after")
AXES = ("style", "wrapper", "indent", "side", "separator", "path")
INPUT = {}
FRAGMENTS = {}


def initialize(source):
    INPUT.update((i, doc.removesuffix("\n")) for i, doc, _ in examples(source))
    for style, wrapper, indent, path in product(STYLES, WRAPPERS, INDENTS, PATHS):
        text = WRAPPERS[wrapper].format(STYLES[style].format(path))
        pad = INDENTS[indent]
        text = "\n".join(pad + line if line else line for line in text.split("\n"))
        target = unquote(path)
        FRAGMENTS[style, wrapper, indent, path] = (text, target, reference(text)[target] > 0)


def document(number, style, wrapper, indent, side, separator, path):
    probe, target, alone = FRAGMENTS[style, wrapper, indent, path]
    parts = (probe, INPUT[number]) if side == "before" else (INPUT[number], probe)
    return SEPARATORS[separator].join(parts), target, alone


def batch(number):
    counts = Counter()
    summaries = {key: {} for key in AXES}
    samples = {}
    signatures = sha256()
    for params in product(STYLES, WRAPPERS, INDENTS, SIDES, SEPARATORS, PATHS):
        doc, target, alone = document(number, *params)
        expected = reference(doc)[target] > 0
        actual = extract(doc)[target] > 0
        key = ("absent", "extra", "missing", "present")[expected * 2 + actual]
        counts[key] += 1
        counts["changed"] += expected != alone
        for axis, value in zip(AXES, params):
            summaries[axis].setdefault(value, Counter())[key] += 1
        if actual != expected:
            signatures.update((json.dumps(params) + "\n").encode())
            samples.setdefault(key + "/" + params[1], [number, *params])
    return number, counts, summaries, samples, signatures.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--stop", type=int, default=652)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    if not 1 <= args.start <= args.stop <= 652 or args.jobs < 1:
        parser.error("check limits and job count")
    source = raw.decode()
    if "sentinel" in source:
        parser.error("reserved path occurs in source")
    totals = Counter()
    aggregates = {key: {} for key in AXES}
    per_example = Counter()
    sample = {}
    digest = sha256()
    meta = {"checker": sha256(Path(check_links.__file__).read_bytes()).hexdigest(),
            "generator": sha256(Path(__file__).read_bytes()).hexdigest(), "start": args.start}
    with Pool(args.jobs, initialize, (source,)) as pool:
        for number, row, dimensions, cases, signature in pool.imap(batch, range(args.start, args.stop+1)):
            totals.update(row)
            per_example[number] = row["extra"] + row["missing"]
            digest.update(f"{number}:{signature}\n".encode())
            for axis, items in dimensions.items():
                for value, stats in items.items():
                    aggregates[axis].setdefault(value, Counter()).update(stats)
            for key, case in cases.items():
                sample.setdefault(key, case)
            if number % 16 == 0 or number == args.stop:
                n = sum(totals[k] for k in ("absent", "extra", "missing", "present"))
                assert n == (number - args.start + 1) * 12288
                report = dict(**meta, stop=number, trials=n, totals=totals,
                              breakdown=aggregates, highest=per_example.most_common(12),
                              first_examples=sample, signature=digest.hexdigest())
                temp = args.output.with_suffix(".tmp")
                temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
                temp.replace(args.output)
                print(number, n, dict(totals), flush=True)


if __name__ == "__main__":
    main()
