"""Simulate one missing target at a time in a disposable documentation copy."""
from collections import Counter, defaultdict
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_links import scan
from review_docs import review


def exercise(root):
    refs = defaultdict(list)

    def visit(page, number, target):
        url = urlsplit(target)
        if url.scheme or url.netloc or not url.path:
            return
        path = unquote(url.path)
        base = root if path.startswith("/") else page.parent
        dest = (base / path.lstrip("/")).resolve()
        if dest != page and dest.is_relative_to(root) and dest.is_file():
            refs[dest.relative_to(root)].append((page.relative_to(root).as_posix(), number, target))

    count, problems = scan(root, anchors=True, on_link=visit)
    if not count or problems or not refs:
        raise ValueError("Expected a clean documentation tree with linked files")
    observed = 0
    with TemporaryDirectory() as folder:
        after = Path(folder) / "snapshot"
        # Copy only Markdown text. Other destinations require only a placeholder.
        for rel in refs:
            dest = after / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.touch()
        sources = {source for items in refs.values() for source, _, _ in items}
        pages = {path for path in refs if path.suffix.lower() == ".md"}
        for rel in pages | {Path(source) for source in sources}:
            dest = after / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((root / rel).read_bytes())
        for rel, expected in refs.items():
            file = after / rel
            parked = Path(folder) / "parked"
            file.rename(parked)
            try:
                report = review(root, after)
                seen = Counter((i["source"], i["line"], i["target"])
                               for i in report["introduced"] if i["reason"] == "missing")
                if (seen != Counter(expected) or report["possible_retargets"]
                        or len(report["introduced"]) != len(expected)):
                    raise AssertionError(f"Unexpected findings for {rel}")
                observed += len(expected)
            finally:
                parked.rename(file)
        if scan(after, anchors=True)[1]:
            raise AssertionError("The restored snapshot has unresolved links")
    return count, len(refs), observed


if __name__ == "__main__":
    documents, removals, warnings = exercise(Path(__file__).resolve().parents[1])
    print(f"Scanned {documents} documents. Verified {removals} removals and {warnings} missing links.")
