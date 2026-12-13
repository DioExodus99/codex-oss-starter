"""Test local fragment warnings against a constructed inventory of locations."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from multiprocessing import Pool
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_links

# Each block describes a heading flag and the distinct locations explicitly
# assigned by its author. Two attributes on one element may name the same spot.
BLOCKS = (
    ("heading", "# Topic", True, ()),
    ("underlined", "Topic\n=====", True, ()),
    ("styled", "## Topic!", True, ()),
    ("name", '<a name="topic"></a>', False, ("topic",)),
    ("id", '<a id="topic"></a>', False, ("topic",)),
    ("same_element", '<a name="topic" id="topic"></a>', False, ("topic",)),
    ("two_elements", '<a name="topic"></a> and <a id="topic"></a>', False, ("topic", "topic")),
    ("aliases", '<a id="topic" name="other"></a>', False, ("topic", "other")),
    ("entity", 'See <a id="top&#105;c"></a>', False, ("topic",)),
    ("suffix", '<a id="topic-1"></a>', False, ("topic-1",)),
    ("case", '<a name="Topic"></a>', False, ("Topic",)),
    ("second", '<a id="other"></a>', False, ("other",)),
    ("example", '~~~html\n<a id="topic"></a>\n~~~', False, ()),
    ("literal", 'Use `<a id="topic"></a>`.', False, ()),
    ("comment", '<!-- <a id="topic"></a> -->', False, ()),
    ("raw", '<div>\n<a id="topic"></a>\n<a id="other"></a>\n</div>', False, ("topic", "other")),
    ("indented", '    <a name="topic"></a>', False, ()),
    ("text", "Ordinary prose.", False, ()),
)
LINKS = (("topic", "topic"), ("t%6Fpic", "topic"), ("topic-1", "topic-1"),
         ("topic-2", "topic-2"), ("Topic", "Topic"), ("other", "other"))


def batch(job):
    size, first = job
    classes = ("valid", "missing anchor", "ambiguous anchor")
    confusion = {kind: Counter() for kind in classes}
    samples = {}
    docs = 0
    exact = 0
    with TemporaryDirectory() as folder:
        root = Path(folder)
        references = [f"[Read](guide.md#{fragment})" for fragment, _ in LINKS]
        (root / "index.md").write_text("\n".join(references), encoding="utf-8")
        for rest in product(BLOCKS, repeat=size - 1):
            blocks = (BLOCKS[first],) + rest
            text = "\n\n".join(block[1] for block in blocks)
            (root / "guide.md").write_text(text, encoding="utf-8")
            expected = Counter(name for block in blocks for name in block[3])
            for i in range(sum(block[2] for block in blocks)):
                expected[f"topic-{i}" if i else "topic"] += 1
            count, findings = check_links.scan(root, anchors=True)
            assert count == 2
            observed = {item.line: item.reason for item in findings}
            assert len(observed) == len(findings)
            assert all(f.source == "index.md" and 1 <= f.line <= len(LINKS) for f in findings)
            matched = True
            for number, (fragment, name) in enumerate(LINKS, 1):
                want = "missing anchor" if not expected[name] else (
                    "ambiguous anchor" if expected[name] > 1 else "valid")
                got = observed.get(number, "valid")
                confusion[want][got] += 1
                if want != got:
                    matched = False
                    samples.setdefault(f"{want}/{got}", [fragment, *[b[0] for b in blocks]])
            exact += matched
            docs += 1
    return docs, exact, confusion, samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", type=int, default=2, choices=range(1, 5))
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")
    report = dict(checker=sha256(Path(check_links.__file__).read_bytes()).hexdigest(),
                  generator=sha256(Path(__file__).read_bytes()).hexdigest(),
                  size=args.size, docs=0, exact=0, confusion={}, examples={})
    with Pool(args.jobs) as pool:
        for docs, exact, matrix, samples in pool.imap(batch, product([args.size], range(len(BLOCKS)))):
            report["docs"] += docs
            report["exact"] += exact
            for kind, row in matrix.items():
                report["confusion"].setdefault(kind, Counter()).update(row)
            for k, sample in samples.items():
                report["examples"].setdefault(k, sample)
            print(report["docs"], report["exact"], flush=True)
    assert report["docs"] == len(BLOCKS) ** args.size
    assert sum(sum(r.values()) for r in report["confusion"].values()) == report["docs"] * len(LINKS)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
