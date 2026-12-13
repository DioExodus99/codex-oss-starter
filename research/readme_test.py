"""Score a pinned local collection without fetching files or printing destinations."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import interactions
from media_test import Resources
from renderer_review import grid
from renderer_sample import classify
from spec_audit import paths

MANIFEST = Path(__file__).with_name("readmes.json")


def resources(html):
    parser = Resources()
    parser.feed(html)
    parser.close()
    return paths(parser.urls + parser.embeds)


def score(text):
    before = paths(url for _, url in interactions.BASE.targets(text.splitlines()))
    after = grid.extract(text)
    first = resources(grid.MD.render(text))
    output = subprocess.run(["pandoc", "--sandbox", "--from=commonmark", "--to=html"],
                            input=text, encoding="utf-8", capture_output=True, check=True, timeout=30)
    second = resources(output.stdout)
    return dict(markdown_it=sum(first.values()), pandoc=sum(second.values()),
                before=sum(before.values()), after=sum(after.values()),
                before_class=classify(first, second, before), after_class=classify(first, second, after),
                before_only=sum((before - after).values()), after_only=sum((after - before).values()),
                positive=bool(first or second))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("previous", type=Path)
    args = parser.parse_args()
    interactions.initialize(args.previous)
    files = json.loads(MANIFEST.read_text(encoding="utf-8"))
    version = subprocess.check_output(["pandoc", "--version"], text=True).splitlines()[0]
    report = dict(manifest=sha256(MANIFEST.read_bytes()).hexdigest(),
                  previous=sha256(args.previous.read_bytes()).hexdigest(),
                  checker=sha256(Path(grid.check_links.__file__).read_bytes()).hexdigest(),
                  pandoc_version=version, before_classes=Counter(), after_classes=Counter(),
                  totals=Counter(), scores={})
    for item in files:
        if "status" in item:
            continue
        repo = item["repo"]
        path = args.folder / (repo.replace("/", "--") + ".md")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != item["sha256"]:
            parser.error(f"unexpected source digest for {repo}")
        result = score(raw.decode("utf-8-sig"))
        report["scores"][repo] = result
        for key in ("markdown_it", "pandoc", "before", "after", "before_only", "after_only", "positive"):
            report["totals"][key] += result[key]
        for key in ("before", "after"):
            report[key + "_classes"][result[key + "_class"]] += 1
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
