"""Join published examples. Store only their IDs and aggregate discrepancies."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from multiprocessing import Pool
from pathlib import Path

from markdown_it import MarkdownIt

from spec_audit import Destinations, examples, paths, check_links

MD = MarkdownIt("commonmark")
SEPARATORS = {"adjacent": "", "space": " ", "newline": "\n", "blank": "\n\n"}
DOCS = {}
SOLO = {}


def reference(text):
    parser = Destinations()
    parser.feed(MD.render(text))
    parser.close()
    return paths(parser.urls)


def extract(text):
    return paths(target for _, target in check_links.targets(text.splitlines()))


def initialize(source):
    DOCS.update((i, doc.removesuffix("\n")) for i, doc, _ in examples(source))
    for i, doc in DOCS.items():
        expected = reference(doc)
        SOLO[i] = expected, extract(doc) == expected


def batch(job):
    seam, first = job
    left, left_ok = SOLO[first]
    totals = Counter()
    errors = []
    for second, doc in DOCS.items():
        right, right_ok = SOLO[second]
        joined = DOCS[first] + SEPARATORS[seam] + doc
        want = reference(joined)
        got = extract(joined)
        totals["pairs"] += 1
        totals["changed_path_counts"] += (want != left + right)
        totals["positive"] += bool(want)
        totals["both_alone_pass"] += left_ok and right_ok
        if want != got:
            totals["errors"] += 1
            totals["positive_errors"] += bool(want)
            totals["missing_paths"] += sum((want - got).values())
            totals["extra_paths"] += sum((got - want).values())
            if left_ok and right_ok:
                totals["join_only_errors"] += 1
            errors.append(second)
    return first, totals, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--limit", type=int, default=652, help="number of left examples")
    parser.add_argument("--seam", choices=SEPARATORS, action="append")
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if sha256(raw).hexdigest() != "257c41ad946f7a1414a499aca402a1aa8fdac3678532266611348c1cf54f4b80":
        parser.error("expected spec.txt from CommonMark 0.31.2")
    if not (1 <= args.limit <= 652 and args.jobs >= 1):
        parser.error("invalid left limit or job count")
    source = raw.decode()
    report = dict(source=sha256(raw).hexdigest(), limit=args.limit,
                  checker=sha256(Path(check_links.__file__).read_bytes()).hexdigest(),
                  scores={})
    with Pool(args.jobs, initialize, (source,)) as pool:
        for seam in args.seam or SEPARATORS:
            left = Counter()
            right = Counter()
            totals = Counter()
            sample = []
            digest = sha256()
            jobs = [(seam, n) for n in range(1, args.limit + 1)]
            for i, row, failed in pool.imap(batch, jobs):
                totals.update(row)
                left[i] += len(failed)
                right.update(failed)
                for j in failed:
                    digest.update(f"{i},{j}\n".encode())
                if failed and len(sample) < 10:
                    sample.append([i, failed[0]])
            assert totals["pairs"] == 652 * args.limit
            report["scores"][seam] = dict(counts=totals, first_failures=sample,
                                           most_left=left.most_common(8),
                                           most_right=right.most_common(8),
                                           error_ids_sha256=digest.hexdigest())
            temp = args.output.with_suffix(".tmp")
            temp.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            temp.replace(args.output)
            print(seam, dict(totals), flush=True)


if __name__ == "__main__":
    main()
