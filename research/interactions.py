"""Deterministic paired Markdown trials. Run with /usr/bin/python3 or markdown-it-py 3.0.0."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from multiprocessing import Pool
from pathlib import Path
from random import Random

from benchmark import MD, reference, check_links

FAMILIES = (
    "definition_wrap", "title_wrap", "heading_boundary", "rule_boundary",
    "quote_depth", "list_fence", "indented_after_heading", "code_span_wrap",
    "html_block", "inline_comment", "quoted_comment", "nested_link",
    "linked_image", "escaped_label", "definition_priority", "reference_gap",
    "code_runs", "broken_fence", "empty_destination", "angle_brackets",
    "paragraph_indent", "quote_exit", "multiline_label", "list_definition",
)
BASE = None


def initialize(old):
    global BASE
    spec = spec_from_file_location("baseline", old)
    BASE = module_from_spec(spec)
    spec.loader.exec_module(BASE)


def documents(name, rng):
    """Produce a clean control and one edit in the same surrounding document."""
    pick = rng.choice
    label = pick(("a", "Guide", "β", "10", "a b", "**go**", "C++", "read-me"))
    alias = pick(("ref", "R2", "a b", "δ", "two words", "doc-42", "FILE", "x"))
    stem = pick(("a", "z(1)", "a-b", "café", "x%20y", "u&amp;v", "v1.2", "q+1"))
    path = pick(("", "./", "../", "docs/", "src/a/", "/", "a%20b/", "δ/")) + stem
    path += pick((".md", ".png", ".md#top", "/index.md", ".txt", ".md?q=x", "/", ".pdf"))
    title = pick(("", ' "Title"', " 'note'", " (hello)"))
    mark = pick(("!", ""))
    use = f"{mark}[{label}][{alias}]"
    link = f"{mark}[{label}]({path}{title})"
    key = f"[{alias}]:"
    definition = f"{key} {path}{title}"
    pad = " " * rng.randrange(4)
    fence = pick(("~~~", "```", "~~~~", "````"))
    quote = pick(("> ", ">", " > ", "  > "))
    bullet = pick(("- ", "+ ", "* ", "1. "))
    indent = " " * len(bullet)
    left = pick(("", "intro\n\n", "## Chapter\n\n", "[first](start)\n\n"))
    right = pick(("", "\n\n[end](last)", "\n\n`example`", "\n\n---"))
    a = link
    if name == "definition_wrap":
        a = use + "\n\n" + definition
        b = use + "\n\n" + key + "\n" + pad + path + title
    elif name == "title_wrap":
        a = f"{mark}[{label}]({path} \"Title\")"
        b = a.replace(' "Title"', '\n' + pad + '"Title"')
    elif name in ("heading_boundary", "rule_boundary"):
        head = pick(("# heading", "## a", "###")) if name == "heading_boundary" else pick(("---", "***", "___"))
        a = head + "\n\n" + pad + definition + "\n\n" + use
        b = a.replace("\n\n", "\n", 1)
    elif name == "quote_depth":
        a = f"{quote}{fence}\n{quote}{link}\n{quote}{fence}"
        b = "\n".join(quote + s for s in a.splitlines())
    elif name == "list_fence":
        a = f"{fence}md\n{link}\n{fence}"
        b = f"{bullet}{fence}md\n{indent}{link}\n{indent}{fence}"
    elif name == "indented_after_heading":
        a = f"# Heading\n\n    {link}"
        b = a.replace("\n\n", "\n")
    elif name == "code_span_wrap":
        ticks = pick(("`", "``", "```"))
        a = f"see {ticks}example {link}{ticks}"
        b = a.replace("example ", "example\n" + pad)
    elif name == "html_block":
        tag = pick(("div", "pre", "table", "script"))
        b = f"<{tag}>\n{link}\n</{tag}>"
    elif name == "inline_comment":
        a = "see <!-- " + link + " -->"
        b = a.replace("<!-- ", "<!--\n" + pad)
    elif name == "quoted_comment":
        a = f"<!--\n{link}\n-->"
        b = "\n".join(quote + s for s in a.splitlines())
    elif name == "nested_link":
        a = f"[{label}]({path}{title})"
        b = f"[see {a}](outer.md)"
    elif name == "linked_image":
        a = f"![{label}]({path}{title})"
        b = f"[{a}](outer.md)"
    elif name == "escaped_label":
        b = "\\" + link
    elif name == "definition_priority":
        a = use + "\n\n" + definition
        b = a + "\n" + pad + key + " other.md"
    elif name == "reference_gap":
        a = use + "\n\n" + definition
        b = a.replace("][", "] [", 1)
    elif name == "code_runs":
        ticks = "`" * rng.randint(1, 5)
        a = f"see {ticks} {link} {ticks}"
        b = a + "`"
    elif name == "broken_fence":
        a = f"{fence}md\n{fence}\n{link}"
        b = f"{fence}md\n{fence[:-1]}\n{link}"
    elif name == "empty_destination":
        b = f"{mark}[{label}]()" + link
    elif name == "angle_brackets":
        b = f"{mark}[{label}](<{path}>{title})"
    elif name == "paragraph_indent":
        a = "intro\n\n    " + link
        b = "intro\n    " + link
    elif name == "quote_exit":
        a = f"{quote}{fence}\n{quote}{link}"
        b = f"{quote}{fence}\n{link}"
    elif name == "multiline_label":
        b = f"{mark}[{label}\n{pad}continued]({path}{title})"
    elif name == "list_definition":
        a = definition + "\n\n" + use
        b = bullet + a
    else:
        raise KeyError(name)
    return left + a + right, left + b + right


def result(module, doc):
    return [MD.normalizeLink(url) for _, url in module.targets(doc.splitlines())]


def batch(job):
    name, seed, n = job
    rng = Random(f"{name}/{seed}")
    counts = Counter()
    example = {}
    for _ in range(n):
        pair = documents(name, rng)
        old = new = True
        for doc in pair:
            expected = reference(doc)
            before = result(BASE, doc)
            after = result(check_links, doc)
            old &= before == expected
            new &= after == expected
            if after != expected and "miss" not in example:
                example["miss"] = [doc, expected, after]
            if before != expected and after == expected and "fix" not in example:
                example["fix"] = [doc, expected, before]
        counts[("both", "lost", "fixed", "neither")[(not old)*2 + (not new)]] += 1
    return name, counts, example


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--pairs", type=int, default=1024)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if min(args.pairs, args.jobs, args.rounds) < 1:
        parser.error("counts must be positive")
    scores = {name: Counter() for name in FAMILIES}
    examples = {name: {} for name in FAMILIES}
    def digest(path):
        return sha256(Path(path).read_bytes()).hexdigest()
    meta = dict(first=args.first, pairs_per_family_per_round=args.pairs,
                baseline=digest(args.baseline), candidate=digest(check_links.__file__),
                generator=digest(__file__))
    with Pool(args.jobs, initialize, (args.baseline,)) as pool:
        for j in range(args.rounds):
            jobs = [(name, args.first + j, args.pairs) for name in FAMILIES]
            for name, row, cases in pool.map(batch, jobs, 1):
                scores[name].update(row)
                for kind, example in cases.items():
                    examples[name].setdefault(kind, example)
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(dict(**meta, rounds=j+1, scores=scores, examples=examples),
                                       indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            temp.replace(args.output)
            print(j+1, (j+1)*len(FAMILIES)*args.pairs, flush=True)


if __name__ == "__main__":
    main()
