"""Trace known line shifts and temporary moves in locally supplied README snapshots."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from compare_sections import index
from review_git import git
from trace_section import trace


PREFIXES = ("-start", "café #1", "[guide]*", "防止", "tab\there", "a\nnewline",
            ":(exclude)manual", "100%", "UPPER.MD", "plain")


def load_inputs(folder):
    for item in json.loads((HERE / "readmes.json").read_bytes()):
        if "status" in item:
            continue
        name = item["repo"]
        content = (folder / (name.replace("/", "--") + ".md")).read_bytes()
        if sha256(content).hexdigest() != item["sha256"]:
            raise ValueError(f"Input digest mismatch for {name}")
        anchors, bodies = index(content.decode("utf-8-sig"))
        choices = {rows[0].anchor for rows in bodies.values()
                   if len(rows) == 1 and rows[0].anchor in anchors}
        yield name, (content, sorted(choices))


def history(root, branch, inputs, prefix, edited):
    stream = bytearray()
    for i in range(5):
        stream.extend((f"commit refs/heads/{branch}\n"
                       f"committer Reviewer <tester@example.invalid> {1700000000+i} +0000\n"
                       "data 4\nstep\ndeleteall\n").encode())
        for name, (content, _) in inputs.items():
            path = f"{prefix}/{name}/README.md"
            if i in (1, 2, 4):
                content = b"\n" + content
            if i == 2:
                path = "moved/" + path
                if edited:
                    content += b"\nEdited during move.\n"
            quoted = json.dumps(path, ensure_ascii=False)
            stream.extend(f"M 100644 inline {quoted}\ndata {len(content)}\n".encode())
            stream.extend(content + b"\n")
        stream.extend(b"\n")
    git(root, "fast-import", "--quiet", data=bytes(stream))


def check(repo, branch, path, anchor, edited):
    result = trace(repo, path, quote(anchor, safe=""), branch + "~4", branch,
                   summary=True, find_renames=True)
    events = result["events"]
    assert [e["status"] for e in events] == ["same", "same", "unavailable", "same", "same"]
    assert events[1]["landing_line"] == events[0]["landing_line"] + 1
    assert result["first_change"] == events[2]["commit"]
    assert result["summary"]["review_commits"] == 1
    assert result["summary"]["intervals"][0]["next_same"] == events[3]["commit"]
    if edited:
        assert "suggested_document" not in events[2]
    else:
        assert events[2]["suggested_document"] == "moved/" + path


def run(folder, fmt):
    inputs = dict(load_inputs(folder))
    sections = {name: len(anchors) for name, (_, anchors) in inputs.items()}
    rows = {}
    with TemporaryDirectory() as temp:
        root = Path(temp)
        nested = root / "nested"
        nested.mkdir()
        git(root, "init", "-q", "--template=", "--object-format=" + fmt)
        git(root, "config", "diff.relative", "true")
        git(root, "config", "core.quotePath", "false")
        for number, prefix in enumerate(PREFIXES):
            counts = {}
            for edited, label in enumerate(("exact", "edited")):
                branch = f"trial-{number}-{label}"
                history(root, branch, inputs, prefix, edited)
                counts[label] = 0
                for name, (_, anchors) in inputs.items():
                    for anchor in anchors:
                        check(nested, branch, f"{prefix}/{name}/README.md", anchor, edited)
                        counts[label] += 1
            rows[prefix] = counts
            print(repr(prefix), counts, file=sys.stderr, flush=True)
    return dict(sections=sections, paths=rows, manifest=sha256((HERE / "readmes.json").read_bytes()).hexdigest(),
                generator=sha256(Path(__file__).read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--object-format", choices=("sha1", "sha256"), default="sha1")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions for this replay")
    print(json.dumps(run(args.folder, args.object_format), indent=2, sort_keys=True))
