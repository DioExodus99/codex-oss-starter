# Can two clean endpoints hide a broken reader journey?

A link to the server instructions points to the client for two commits. The writer then edits the document and eventually restores the original text. Comparing the first and last versions gives a clean result. A maintainer looking into a reader report needs the intermediate history.

[The replay](history_replay.py) creates a disposable local Git repository. Every commit changes a counter. A second file links to the first Setup heading of a guide. Only some commits change the guide. The first ten commits follow this pattern.

| Position | Change to the guide | Trace result |
| ---: | --- | --- |
| 1 | Server before client | Same, the baseline |
| 2 | None | No duplicate event |
| 3 | Swap both sections | Moved to `#setup-1` |
| 4 | None | No duplicate event |
| 5 | Edit the server text and restore section order | Unverified |
| 6 | None | No duplicate event |
| 7 | Restore the original body | Same |
| 8 | Remove the file | Unavailable |
| 9 | Restore the file | Same |
| 10 | None | No duplicate event |

Each subsequent cycle begins with the same guide as the previous cycle ended with. The trace evaluates the original base identity throughout. An unverified result tells the reviewer that the evidence changed. It does not establish a wrong destination.

## Try it

Use Git and Python 3.10+ from the project root. The one-cycle run is a quick demonstration. The longer run exercises the maximum supported range.

~~~sh
python research/history_replay.py
python research/recheck.py history
~~~

## Results

For [the tested revision](https://github.com/DioExodus99/codex-oss-starter/commit/25a2a8b6ce21d8b10fc0b6ca6ee2e4bef65183fa), Python 3.12 and 3.13 produced [identical results](history-results.json). The two endpoints had zero alerts. The first revision flagged by the trace was commit three. Across 1,000 commits it reported 501 events, comprising the baseline and 500 changes.

- 100 moves had the expected replacement heading.
- 100 edits could no longer be verified against the original body.
- 100 removals made the path unavailable.
- 201 matches included the initial observation and both recoveries per cycle.

The script validates every reported commit ID and event against the construction schedule. It also checks that a 999-commit limit rejects the full range. Commit IDs are omitted from the saved summary to keep results comparable across Git object formats.

This is a repeated, deliberately simple history. It tests event order, missing files, recovery and range handling. It cannot show how common these changes are, establish an author's intent or validate a hosted site's rendering.

## Do batched Git reads change a trace?

The [earlier tracer](https://github.com/DioExodus99/codex-oss-starter/tree/9932a9f5ce70b262b56bb56ae2fd6310d427df17) inspected each commit separately. The [revised tracer](https://github.com/DioExodus99/codex-oss-starter/tree/63689c5c3631666d783049d5a49849f16f11b9d7) looks up the path once, compares adjacent first-parent pairs together and reads each distinct file version once. In the 1,000-commit example, all 501 events and the complete report matched. Tracing alone used 1,404 Git invocations before and six after. More than 32 distinct versions require additional content batches.

The [range experiment](trace_windows.py) uses a guide whose path contains an accent, spaces, brackets, a percent sign and a literal asterisk. A second path that would match a wildcard changes every time. The example cycles through an execute-bit change, a reorder, a rewrite, renamed headings, deletion, a symbolic link, a directory in place of the guide, recovery and ambiguous text.

Within 120 commits, the generator selects 60 starts with a known first topic. Each start is paired with every ending from itself through commit 120. It predicts the position, status, lines and destination from the topic IDs, then checks each event and the first warning. Both identity rules use a generated Setup address. One follows the exact section body and the other follows a unique marker under the heading.

| Per identity rule and Git format | Earlier | Revised |
| --- | ---: | ---: |
| Overlapping ranges | 3,700 | 3,700 |
| Commit visits across those ranges | 152,090 | 152,090 |
| Git invocations during tracing | 241,130 | 22,140 |

The [eight records](trace-windows.json) cover both versions, both identity rules and both Git object formats. All four pairs of full report digests matched. These 14,800 comparisons overlap heavily. They test equivalence on a known history. They cannot measure accuracy on independent projects. Invocation counts exclude fixture creation and do not measure wall time.

### Repeat the range test

Use Linux with Python 3.12, Git supporting both object formats, and a clone containing both commits. Start with `python research/trace_windows.py` for one cycle. The full old runs can take many minutes. Keep Python assertions enabled.

~~~sh
set -eu
work=$(mktemp -d)
echo "$work"
for stage in old new
do
  rev=9932a9f5ce70b262b56bb56ae2fd6310d427df17
  if [ "$stage" = new ]; then rev=63689c5c3631666d783049d5a49849f16f11b9d7; fi
  mkdir -p "$work/$stage/research"
  cp research/trace_windows.py "$work/$stage/research/"
  for file in check_links.py compare_sections.py review_docs.py review_git.py trace_section.py
  do
    git show "$rev:$file" > "$work/$stage/$file"
  done
  for fmt in sha1 sha256
  do
    for kind in body marker
    do
      python3 "$work/$stage/research/trace_windows.py" --identity "$kind" --object-format "$fmt" --cycles 10 > "$work/$stage/$fmt-$kind.json"
    done
  done
done
python3 - "$work" <<'PY'
import json, pathlib, sys
saved = json.loads(pathlib.Path("research/trace-windows.json").read_bytes())
for stage in ("old", "new"):
    for case, expected in saved[stage].items():
        actual = pathlib.Path(sys.argv[1], stage, case + ".json")
        assert json.loads(actual.read_bytes()) == expected, case
print("All eight records match.")
PY
~~~
