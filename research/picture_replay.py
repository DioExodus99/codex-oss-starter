"""Extend the frozen two-renderer comparison for single-URL picture sources only."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

import markdown_it
from readme_test import MANIFEST, Resources, grid, paths
from spec_audit import check_links


class SingleCandidate(Resources):
    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attrs):
        super().handle_starttag(tag, attrs)
        values = dict(attrs)
        if tag == "source" and "src" in values:
            self.sources.append(values["src"])
        if tag in ("img", "source") and "srcset" in values:
            url = (values["srcset"] or "").strip()
            if not re.fullmatch(r"[^,\s]+", url):
                raise ValueError("This control covers only one simple candidate per attribute")
            self.sources.append(url)


def measure(html, actual):
    parser = SingleCandidate()
    parser.feed(html)
    parser.close()
    baseline = paths(parser.urls + parser.embeds)
    additional = paths(parser.sources)
    extended = baseline + additional
    return dict(historical_paths=sum(baseline.values()), historical_match=actual == baseline,
                picture_sources=len(parser.sources), extra_local=sum(additional.values()),
                extended_paths=sum(extended.values()), extended_match=actual == extended,
                missed=sum((extended - actual).values()), extra=sum((actual - extended).values()))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    totals = {key: Counter() for key in ("markdown_it", "pandoc")}
    changed = {}
    for item in json.loads(MANIFEST.read_text(encoding="utf-8")):
        if "status" in item:
            continue
        repo = item["repo"]
        raw = (args.folder / (repo.replace("/", "--") + ".md")).read_bytes()
        if sha256(raw).hexdigest() != item["sha256"]:
            parser.error(f"Incorrect input for {repo}")
        text = raw.decode("utf-8-sig")
        actual = grid.extract(text)
        second = subprocess.run(["pandoc", "--sandbox", "--from=commonmark", "--to=html"],
                                input=text, encoding="utf-8", capture_output=True,
                                check=True, timeout=30).stdout
        for name, html in (("markdown_it", grid.MD.render(text)), ("pandoc", second)):
            result = measure(html, actual)
            totals[name].update(result)
            totals[name]["documents"] += 1
            if result["picture_sources"] or not result["extended_match"]:
                changed.setdefault(repo, {})[name] = result
    print(json.dumps(dict(manifest=sha256(MANIFEST.read_bytes()).hexdigest(),
                          checker=sha256(Path(check_links.__file__).read_bytes()).hexdigest(),
                          markdown_it=markdown_it.__version__,
                          pandoc=subprocess.check_output(["pandoc", "--version"], text=True).splitlines()[0],
                          totals=totals, details=changed), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
