"""Count section comparison index builds during ordinary and wide edits."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_docs


def exercise(size, changed, *, follow):
    with TemporaryDirectory() as temp:
        old, new = [Path(temp) / name for name in ("old", "new")]
        old.mkdir()
        new.mkdir()
        sources = []
        for i in range(size):
            sources.append(f"[Server {i}](guide-{i}.md#setup)")
            server = f"## Setup\nRun server {i} locally.\nOpen server {i} logs."
            client = f"## Setup\nOpen client {i}.\nConnect to server {i}."
            tail = "\n\n".join(f"### Step {step}\nInstructions for {step} on page {i}."
                                for step in range(10))
            body = "\n\n".join([server, client, tail])
            revised = "\n\n".join([client, server, tail]) if i < changed else body
            (old / f"guide-{i}.md").write_text(body, encoding="utf-8")
            (new / f"guide-{i}.md").write_text(revised, encoding="utf-8")
        for folder in (old, new):
            (folder / "index.md").write_text("\n".join(sources), encoding="utf-8")
        builds = 0
        original = review_docs.index

        def count(*args, **kwargs):
            nonlocal builds
            builds += 1
            return original(*args, **kwargs)

        with patch.object(review_docs, "index", count):
            start = perf_counter()
            report = review_docs.review(old, new, follow_edits=follow, explain=True)
            seconds = perf_counter() - start
        assert report["current_problems"] == report["previous_problems"] == 0
        assert len(report["possible_retargets"]) == changed
        assert {(m["line"], m["suggested_anchor"]) for m in report["possible_retargets"]} == {
            (i + 1, "setup-1") for i in range(changed)}
        raw = json.dumps(report, sort_keys=True).encode()
        print(f"changed={changed} follow_edits={follow} elapsed={seconds:.3f}s", file=sys.stderr)
        return dict(changed=changed, follow_edits=follow, builds=builds,
                    report_sha256=sha256(raw).hexdigest(), warnings=changed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=20)
    args = parser.parse_args()
    if args.pages < 2:
        parser.error("At least two pages required")
    results = [exercise(args.pages, changed, follow=flag)
               for flag in (False, True) for changed in (0, 1, args.pages)]
    print(json.dumps(dict(pages=args.pages, results=results), indent=2, sort_keys=True))
