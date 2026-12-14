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
python research/history_replay.py --cycles 100 > /tmp/history-results.json
diff research/history-results.json /tmp/history-results.json
~~~

## Results

For [the tested revision](https://github.com/DioExodus99/codex-oss-starter/commit/25a2a8b6ce21d8b10fc0b6ca6ee2e4bef65183fa), Python 3.12 and 3.13 produced [identical results](history-results.json). The two endpoints had zero alerts. The first revision flagged by the trace was commit three. Across 1,000 commits it reported 501 events, comprising the baseline and 500 changes.

- 100 moves had the expected replacement heading.
- 100 edits could no longer be verified against the original body.
- 100 removals made the path unavailable.
- 201 matches included the initial observation and both recoveries per cycle.

The script validates every reported commit ID and event against the construction schedule. It also checks that a 999-commit limit rejects the full range. Commit IDs are omitted from the saved summary to keep results comparable across Git object formats.

This is a repeated, deliberately simple history. It tests event order, missing files, recovery and range handling. It cannot show how common these changes are, establish an author's intent or validate a hosted site's rendering.
