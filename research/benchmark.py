"""Finite differential test of inline destination extraction. See research/README.md."""
import argparse
import gzip
import itertools
import json
from multiprocessing import Pool
from pathlib import Path
import sys

from markdown_it import MarkdownIt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_links

MD = MarkdownIt("commonmark")
CONTEXTS = {
    "plain": "%s", "list": "- %s", "quote": "> %s", "heading": "## %s",
    "emphasis": "**%s**", "near_code": "`x` %s", "inline_code": "`%s`",
    "double_code": "``%s``", "fence": "```md\n%s\n```",
    "tilde": "~~~\n%s\n~~~", "indent": "    %s",
    "quote_fence": "> ~~~\n> %s\n> ~~~", "comment": "<!-- %s -->",
    "adjacent": "[prev](ref.md)%s", "after": "%s [next](end.md)",
    "unmatched_tick": "`example %s",
}
LABELS = ("doc", "a b", "π", "x [y]", r"x\]y", "**b**", "`a`", "")
TITLES = ("", ' "note"', " 'note'", " (note)", '  "two words"', "  ", "\t't'", ' "a(b)"')
PREFIXES = ("", "./", "../", "docs/", "a/b/", "/", "data%20set/", "α/")
STEMS = ("file", "v1.2", "a-b", "a_b", "café", "x%20y", "x(y)", "(test)",
         "a(b)c", "a(b(c))", "a%28b%29", r"x\(z\)", "a&amp;b", "π", "one+two", "1,2")
SUFFIXES = (".md", ".png", ".md#sec", ".md?q=1", "/index.md", ".txt", "#ref", "/")
SHARDS = list(itertools.product(CONTEXTS, LABELS))


def cases(shard):
    context, label = SHARDS[shard]
    for title, prefix, stem, suffix, mark in itertools.product(
            TITLES, PREFIXES, STEMS, SUFFIXES, ("", "!")):
        yield CONTEXTS[context] % f"{mark}[{label}]({prefix}{stem}{suffix}{title})"


def reference(doc):
    return [t.attrs["src" if t.type == "image" else "href"]
            for block in MD.parse(doc) for t in block.children or []
            if t.type in ("link_open", "image")]


def run(job):
    shard, folder, mode = job
    path = folder / f"{shard}.jsonl.gz"
    if mode == "reference":
        with gzip.open(path, "wt", compresslevel=1) as out:
            for doc in cases(shard):
                print(json.dumps(reference(doc)), file=out)
        return
    counts = dict(exact=0, fewer=0, extra=0, different=0)
    with gzip.open(path, "rt") as source:
        for doc, line in zip(cases(shard), source, strict=True):
            want = json.loads(line)
            got = [MD.normalizeLink(url) for _, url in check_links.targets(doc.splitlines())]
            key = ("exact" if got == want else "fewer" if len(got) < len(want)
                   else "extra" if len(got) > len(want) else "different")
            counts[key] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("reference", "score"))
    parser.add_argument("cache", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    with Pool(args.jobs) as pool:
        rows = pool.map(run, [(i, args.cache, args.mode) for i in range(len(SHARDS))], 1)
    if args.mode == "score":
        result = {}
        for (context, _), row in zip(SHARDS, rows):
            totals = result.setdefault(context, dict.fromkeys(row, 0))
            for key, value in row.items():
                totals[key] += value
        print(json.dumps(result, indent=2))
