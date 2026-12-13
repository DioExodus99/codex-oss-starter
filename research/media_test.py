"""Repeat the same disputed placements with a broader metric and a PNG control."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from multiprocessing import Pool
from pathlib import Path
import subprocess

from placement_review import grid, renderer, select, setup
from spec_audit import Destinations, paths
from spec_pairs import MD


class Resources(Destinations):
    def __init__(self):
        super().__init__()
        self.embeds = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        if tag == "embed" and (url := dict(attrs).get("src")):
            self.embeds.append(url)


def presence(html, target):
    reader = Resources()
    reader.feed(html)
    reader.close()
    link = bool(paths(reader.urls)[target])
    return link, link or bool(paths(reader.embeds)[target])


def inspect(number):
    signature, rows = select(number)
    if not rows:
        return number, signature, []
    texts = []
    for params, text, _, _ in rows:
        path = params[-1]
        if text.count(path) != 1 or not path.endswith(".md"):
            raise ValueError("expected exactly one editable probe")
        texts.extend([text, text.replace(path, path[:-3] + ".png")])
    results = []
    rendered = iter(renderer.render_html(texts))
    for i, (params, _, target, actual) in enumerate(rows):
        first, broad = presence(MD.render(texts[2*i]), target)
        second, other = presence(next(rendered), target)
        if first == actual:
            raise ValueError("selection mismatch")
        png = target[:-3] + ".png"
        revised = texts[2*i + 1]
        png_first, _ = presence(MD.render(revised), png)
        png_second, _ = presence(next(rendered), png)
        png_actual = bool(grid.extract(revised)[png])
        results.append((params, actual, first, second, broad, other, png_actual, png_first, png_second))
    return number, signature, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    old = json.loads(args.previous.read_text(encoding="utf-8"))
    api = json.loads(subprocess.check_output(
        ["pandoc", "--sandbox", "-f", "commonmark", "-t", "json"], input=b""))["pandoc-api-version"]
    checker = sha256(Path(grid.check_links.__file__).read_bytes()).hexdigest()
    if old["checker"] != checker:
        parser.error("checker must match the original placement review")
    digest = sha256()
    outcomes = sha256()
    results = {name: Counter() for name in ("original", "including_embed", "png")}
    changes = Counter()
    locations = Counter()
    samples = {}
    with Pool(args.jobs, setup, (raw.decode(), api)) as pool:
        for n, signature, rows in pool.imap(inspect, range(1, 653)):
            digest.update(f"{n}:{signature}\n".encode())
            for params, actual, a, b, wide_a, wide_b, png, pa, pb in rows:
                kind = "extra" if actual else "missing"
                key = "pandoc_matches_checker" if actual == b else "renderers_agree"
                outcomes.update((json.dumps([n, *params, kind, key]) + "\n").encode())
                versions = (("original", actual, a, b), ("including_embed", actual, wide_a, wide_b),
                            ("png", png, pa, pb))
                for name, value, first, second in versions:
                    label = renderer.classify(first, second, value)
                    results[name][label] += 1
                changes["checker_png"] += png != actual
                changes["markdown_it_png"] += pa != a
                changes["pandoc_png"] += pb != b
                changes["markdown_it_embed"] += wide_a != a
                changes["pandoc_embed"] += wide_b != b
                changes["png_vs_broader_metric"] += (pa, pb, png) != (wide_a, wide_b, actual)
                if wide_a == wide_b != actual:
                    locations[n] += 1
                    samples.setdefault(kind + "/" + params[1], [n, *params])
            if n % 64 == 0 or n == 652:
                print(n, results["including_embed"], flush=True)
    if digest.hexdigest() != old["signature"] or outcomes.hexdigest() != old["outcomes"]:
        raise ValueError("the original selection or results changed")
    report = dict(checker=checker, signature=digest.hexdigest(), outcomes=outcomes.hexdigest(),
                  results=results, changes=changes, remaining_by_example=locations, samples=samples)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
