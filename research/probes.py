"""Read local README snapshots, then compare paired mutations with the reference."""
from collections import Counter
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from benchmark import MD, reference, check_links


def extracted(doc):
    return [MD.normalizeLink(u) for _, u in check_links.targets(doc.splitlines())]


def probes(url):
    link = f"[guide]({url})"
    yield "gap", link + "`x`", f"[guide]`x`({url})"
    yield "code", "``x``" + link, "``" + link + "``x"
    yield "line_break", link + "\n", f"[guide](\n{url})"
    yield "definition", f"[guide][x]\n\n[x]: {url}", f"[guide][x]\n\n[x] :{url}"
    yield "html_block", link + "\n<!--\n-->", "<!--\n" + link + "\n-->"


def study(path):
    doc = path.read_text(encoding="utf-8")
    expected = reference(doc)
    urls = sorted({u for u in expected if urlsplit(u).path and
                   not urlsplit(u).scheme and not urlsplit(u).netloc})
    results = {}
    for url in urls:
        for name, first, second in probes(url):
            assert Counter(first) == Counter(second)
            a, b = reference(first), reference(second)
            assert a == [url] and b == ([url] if name == "line_break" else []), (url, name, a, b)
            row = results.setdefault(name, dict(pairs=0, both_correct=0))
            row["pairs"] += 1
            row["both_correct"] += int(extracted(first) == a and extracted(second) == b)
    return dict(ordered_match=expected == extracted(doc), occurrences=len(expected),
                local_destinations=len(urls), results=results)


if __name__ == "__main__":
    print(json.dumps({Path(p).stem: study(Path(p)) for p in sys.argv[1:]}, indent=2))
