# Can the reviewer recognize a repair that a project already merged?

A link to a section can break when the destination changes by just one capital letter. We selected three public pull requests whose titles mentioned README anchor fixes. We inspected their diffs for local fragments and selected one English-language README per project. This is a targeted check of known repairs, with no random sampling.

| Merged change | What changed | Findings cleared | Lines flagged when reversed |
| --- | --- | ---: | --- |
| [Agenda #1843](https://github.com/agenda/agenda/pull/1843) | Notification channel heading link | 1 | 1957 |
| [Hardhat #8912](https://github.com/NomicFoundation/hardhat/pull/8912) | Capitalization of a method fragment | 1 | 258 |
| [Gluon #6](https://github.com/douglasjunior/gluon/pull/6) | Encoded characters in emoji headings | 3 | 25, 28, 120 |

[The results](pr-results.json) show five cleared findings in the repair direction. Reversing the changes introduced five missing-anchor findings. Comparing each repaired README with itself produced no new warnings. None of the comparisons reported a section move.

The test uses [the Git reviewer](../review_git.py) on temporary repositories containing only the selected README at each revision. The original files are identified by commit and Git blob ID in [the manifest](pr-snapshots.json). The temporary commits are local fixtures and are never pushed. Some relative files are missing in both snapshots because we omit the rest of each project. Persistent warnings are intentionally excluded from the new findings. We did not run the full repositories or test their hosted websites.

These cases show whether the tool can recognize particular repairs. They do not measure the frequency of mistakes or whether maintainers would welcome a warning. None of the three projects participated in this evaluation or endorsed the tool.

## Replay

Use Git and Python 3.10+ from the repository root. The optional download below retrieves six Markdown files from GitHub. It does not install or run the projects. The [offline replay](pr_replay.py) checks each blob ID and uses temporary Git repositories for all nine comparisons.

~~~sh
work=$(mktemp -d)
python - "$work" <<'PY'
import json, pathlib, re, sys, urllib.request
folder = pathlib.Path(sys.argv[1])
for item in json.loads(pathlib.Path("research/pr-snapshots.json").read_text()):
    for side in ("before", "after"):
        blob = item[side + "_blob"]
        if not re.fullmatch("[0-9a-f]{40}", blob):
            raise ValueError("Invalid blob ID")
        url = f"https://raw.githubusercontent.com/{item['repo']}/{item[side]}/{item['path']}"
        with urllib.request.urlopen(url, timeout=30) as source:
            (folder / (blob + ".md")).write_bytes(source.read())
PY
python research/pr_replay.py "$work" > "$work/observed.json"
diff research/pr-results.json "$work/observed.json"
~~~
