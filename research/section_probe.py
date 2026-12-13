"""Check links from one README to two pinned Markdown documents, locally."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_links import anchor_ids, sections, targets

FILES = ("THESIS.md", "QUESTION_LOG.md")


def audit(root):
    docs = {name: (root / name).read_text(encoding="utf-8-sig").splitlines() for name in FILES}
    items = []
    with (root / "README.md").open(encoding="utf-8-sig") as handle:
        for number, url in targets(handle):
            parts = urlsplit(url)
            if parts.path not in docs or parts.scheme or parts.netloc or not parts.fragment:
                continue
            source = docs[parts.path]
            anchor = unquote(parts.fragment)
            match = next((s for s in sections(source) if s.anchor == anchor), None)
            changed = list(source)
            if match:
                changed[match.line - 1] += " renamed"
            items.append(dict(line=number, document=parts.path,
                              found=anchor in anchor_ids(source),
                              renamed_missing=bool(match and anchor not in anchor_ids(changed))))
    return items


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder), indent=2))
