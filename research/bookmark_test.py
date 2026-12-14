"""Can old bookmarks still misdirect readers when the project has fixed every link?"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review_docs import review


def generated(position):
    return "setup" if position == 0 else f"setup-{position}"


def render(folder, order, condition, *, revised):
    blocks = []
    for i in order:
        marker = f'<a id="topic-{i}"></a>\n' if condition in ("marker", "permanent") else ""
        body = f"Start device {i}."
        if condition == "identical":
            body = "Start the device."
        elif revised and condition != "exact":
            body = f"Switch on unit {i}."
        blocks.append(f"## Setup\n\n{marker}{body}")
    links = [f"[Unit {i}](guide.md#{generated(order.index(i))})" for i in range(len(order))]
    (folder / "guide.md").write_text("\n\n".join(blocks), encoding="utf-8")
    (folder / "index.md").write_text("\n".join(links), encoding="utf-8")


def experiment(size):
    topics = tuple(range(size))
    results = {}
    with TemporaryDirectory() as temp:
        old, new, saved = (Path(temp) / name for name in ("old", "new", "saved.txt"))
        old.mkdir()
        new.mkdir()
        for condition in ("exact", "rewrite", "identical", "marker", "permanent"):
            totals = Counter()
            render(old, topics, condition, revised=False)
            addresses = [f"topic-{i}" if condition == "permanent" else generated(i) for i in topics]
            saved.write_text("\n".join("guide.md#" + a for a in addresses), encoding="utf-8")
            for order in permutations(topics):
                render(new, order, condition, revised=True)
                plain = review(old, new)
                report = review(old, new, bookmarks=saved)
                assert report["bookmark_count"] == size
                assert not report["current_problems"] and not report["previous_problems"]
                assert not plain["possible_retargets"]
                expected = {(i + 1, f"topic-{i}" if condition == "marker" else generated(order.index(i)))
                            for i in topics if condition != "permanent" and order[i] != i}
                moves = report["possible_retargets"]
                assert all(m["source"] == "<bookmarks>" for m in moves)
                actual = {(m["line"], m["suggested_anchor"]) for m in moves}
                assert len(moves) == len(actual)
                totals.update(orders=1, saved=size, stale=len(expected), matched=len(actual & expected),
                              missed=len(expected - actual), extra=len(actual - expected))
            results[condition] = totals
    root = Path(__file__).resolve().parents[1]
    files = [root / f for f in ("review_docs.py", "check_links.py", "compare_sections.py")] + [Path(__file__)]
    return dict(size=size, scores=results, sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in files})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", choices=range(2, 8), type=int, default=3)
    print(json.dumps(experiment(parser.parse_args().size), indent=2, sort_keys=True))
