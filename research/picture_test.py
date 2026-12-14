"""Test candidate extraction, then optionally replay five public picture pairs offline."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_links


DIGEST = "0cdb6cc19254def9fcde38f7a1d1fceda438c5696958d5148040641793ab2967"
TOPICS = ("architecture", "security", "updates", "capacity", "timeline")


def combinations():
    examples = ("small.png", "chart,a.png", "folder/large%20icon.png",
                "data:image/png;base64,AAAA", "https://example.org/photo.svg")
    totals = Counter()
    for tag, first, second, desc, space, context in product(
            ("img", "source"), examples, examples, (("", ""), (" 1x", " 2x"), (" 320w", " 640w")),
            (" ", "\t", "\n"), ("inline", "block", "code", "comment")):
        element = f'<{tag} srcset="{first}{desc[0]},{space}{second}{desc[1]}">'
        sample = {"block": f"<picture>\n{element}\n</picture>", "inline": f"Example {element} here",
                  "code": f"~~~html\n{element}\n~~~", "comment": f"<!-- {element} -->"}[context]
        line = 2 if context == "block" else 1
        expected = [] if context in ("code", "comment") else [(line, first), (line, second)]
        actual = list(check_links.targets(sample.splitlines()))
        totals["cases"] += 1
        totals["expected_urls"] += len(expected)
        totals["observed_urls"] += len(actual)
        totals["incorrect_cases"] += int(actual != expected)
    return totals


def replay(path):
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Expected the pinned POps README. See PICTURES.md.")
    blocks = re.findall(r"<picture>.*?</picture>", data.decode(), re.S)
    assert len(blocks) == 5
    totals = Counter()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "pictures.md").write_text("\n\n".join(blocks), encoding="utf-8")
        images = root / "assets" / "readme"
        images.mkdir(parents=True)
        for topic, suffix in product(TOPICS, ("", "-dark")):
            (images / f"{topic}.en{suffix}.svg").touch()
        assert check_links.scan(root) == (1, [])
        for file in sorted(images.glob("*.svg")):
            file.rename(root / "saved")
            count, findings = check_links.scan(root)
            (root / "saved").rename(file)
            assert count == 1
            observed = [(f.target, f.reason) for f in findings]
            totals["removals"] += 1
            totals["detected"] += int(observed == [(file.relative_to(root).as_posix(), "missing")])
            totals["extra"] += sum(t != file.relative_to(root).as_posix() for t, _ in observed)
        assert check_links.scan(root) == (1, [])
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readme", type=Path)
    args = parser.parse_args()
    result = dict(checker_sha256=sha256(Path(check_links.__file__).read_bytes()).hexdigest(),
                  grid=combinations())
    if args.readme:
        result["public_fixture"] = replay(args.readme)
    print(json.dumps(result, indent=2, sort_keys=True))
