"""Compare local path occurrences with the expected HTML of CommonMark 0.31.2."""
import argparse
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_links

EXAMPLE = re.compile(r"^`{32} example\n(.*?)^\.\n(.*?)^`{32}$", re.MULTILINE | re.DOTALL)


def examples(text):
    for number, match in enumerate(EXAMPLE.finditer(text), 1):
        yield number, match[1].replace("→", "\t"), match[2].replace("→", "\t")


class Destinations(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        key = {"a": "href", "img": "src"}.get(tag)
        if key and (url := dict(attrs).get(key)) is not None:
            self.urls.append(url)


def paths(urls):
    found = Counter()
    for url in urls:
        try:
            parts = urlsplit(url)
        except ValueError:
            found["<invalid>"] += 1
            continue
        if parts.path and not parts.scheme and not parts.netloc:
            found[unquote(parts.path)] += 1
    return found


def audit(spec, verbose=False):
    stats = Counter()
    mismatch = []
    for number, source, html in examples(spec):
        parser = Destinations()
        parser.feed(html)
        parser.close()
        want = paths(parser.urls)
        got = paths(u for _, u in check_links.targets(source.splitlines()))
        stats["examples"] += 1
        stats["with_local_path"] += bool(want)
        stats["expected_paths"] += sum(want.values())
        stats["matched_paths"] += sum((want & got).values())
        stats["missing_paths"] += sum((want - got).values())
        stats["extra_paths"] += sum((got - want).values())
        if want == got:
            stats["exact"] += 1
            stats["exact_with_local_path"] += bool(want)
        else:
            mismatch.append(number)
            if verbose:
                print(number, repr(source), dict(want), dict(got), file=sys.stderr)
    return dict(counts=stats, mismatches=mismatch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    raw = args.spec.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected the LF-encoded spec.txt from CommonMark 0.31.2")
    report = audit(raw.decode(), args.verbose)
    if report["counts"]["examples"] != 652:
        parser.error("incomplete source")
    report["checker_sha256"] = sha256(Path(check_links.__file__).read_bytes()).hexdigest()
    print(json.dumps(report, indent=2))
