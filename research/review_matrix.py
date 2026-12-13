"""Exercise the project review API on pairs of local directories."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product, permutations
import json
from multiprocessing import Pool
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_links
import compare_sections
import review_docs

PATHS = ("guide.md", "./guide.md", "docs/guide.md", "user%20guide.md", "/guide.md")
STYLES = ("inline", "reference", "html", "image")
EDITS = ("keep", "swap_with_edits", "rename", "add_missing", "remove_guide", "repair")
IDENTITY = tuple(range(5))


def page(order, edit):
    parts = []
    for item in order:
        title = "Setup" if edit != "rename" else f"Step {item}"
        body = f"Instruction {item}." + (" Updated." if edit == "swap_with_edits" else "")
        parts.append(f"## {title}\n\n{body}")
    return "\n\n".join(parts)


def anchor(i):
    return "setup" if i == 0 else f"setup-{i}"


def links(path, style, slots):
    content, definitions = [], []
    for i in slots:
        target = f"{path}#{anchor(i)}"
        if style == "reference":
            content.append(f"[Step {i}][r{i}]")
            definitions.append(f"[r{i}]: {target}")
        elif style == "html":
            content.append(f'<a href="{target}">Step {i}</a>')
        else:
            content.append(("!" if style == "image" else "") + f"[Step {i}]({target})")
    return "\n\n".join(content + definitions)


def batch(args):
    path, style, edit, size = args
    stats = Counter()
    case = None
    with TemporaryDirectory() as workspace:
        old, new = (Path(workspace) / name for name in ("old", "new"))
        file = path.lstrip("/").replace("%20", " ")
        for root in (old, new):
            (root / file).parent.mkdir(parents=True)
        (old / file).write_text(page(IDENTITY, "keep"), encoding="utf-8")
        for order in permutations(IDENTITY[:size]):
            order = order + IDENTITY[size:]
            if edit != "remove_guide":
                (new / file).write_text(page(order, edit), encoding="utf-8")
            for mask in range(1, 1 << size):
                slots = [i for i in range(size) if mask & (1 << i)]
                text = links(path, style, slots)
                stale = "\n\n[old](gone.md)"
                addition = stale if edit == "add_missing" else ""
                original = text + stale
                revised = "# Instructions\n\n" + text + ("" if edit == "repair" else stale) + addition
                (old / "readme.md").write_text(original, encoding="utf-8")
                (new / "readme.md").write_text(revised, encoding="utf-8")
                report = review_docs.review(old, new)
                intended = {anchor(i): anchor(order.index(i)) for i in slots if order.index(i) != i}
                expected = intended if edit in ("keep", "add_missing", "repair") else {}
                found = {m["target"].split("#")[-1]: m["suggested_anchor"]
                         for m in report["possible_retargets"]}
                issues = Counter(item["reason"] for item in report["introduced"])
                want = Counter()
                if edit == "rename":
                    want["missing anchor"] = len(slots)
                elif edit == "remove_guide":
                    want["missing"] = len(slots)
                elif edit == "add_missing":
                    want["missing"] = 1
                passed = (found == expected and len(report["possible_retargets"]) == len(expected)
                          and issues == want and report["no_longer_reported"] == int(edit == "repair")
                          and report["previous_problems"] == 1
                          and report["current_problems"] == sum(want.values()) + int(edit != "repair"))
                stats["reviews"] += 1
                stats["exact_policy"] += passed
                stats["expected_new"] += sum(want.values())
                stats["reported_new"] += sum(issues.values())
                stats["expected_suggestions"] += len(expected)
                stats["reported_suggestions"] += len(report["possible_retargets"])
                if edit == "swap_with_edits":
                    stats["moves_hidden_by_edits"] += len(intended)
                if not passed and case is None:
                    case = dict(path=path, style=style, edit=edit, order=order, mask=mask,
                                expected=expected, found=found, wanted=want, issues=issues)
    return edit, stats, case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", type=int, default=3, choices=range(2, 6))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    files = (check_links, compare_sections, review_docs)
    meta = {m.__name__: sha256(Path(m.__file__).read_bytes()).hexdigest() for m in files}
    results = {k: Counter() for k in EDITS}
    examples = {}
    with Pool(args.jobs) as pool:
        jobs = product(PATHS, STYLES, EDITS, [args.size])
        for n, (edit, row, error) in enumerate(pool.imap(batch, jobs, 1), 1):
            results[edit].update(row)
            if error:
                examples.setdefault(edit, error)
            if n % len(EDITS) == 0:
                report = dict(size=args.size, batches=n, hashes=meta, scores=results, examples=examples)
                temp = args.output.with_suffix(".tmp")
                temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
                temp.replace(args.output)
                print(n, sum(r["reviews"] for r in results.values()), len(examples), flush=True)


if __name__ == "__main__":
    main()
