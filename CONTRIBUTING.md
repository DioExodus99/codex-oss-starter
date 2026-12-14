# Contributing

## Report a problem

Open an issue with the smallest example that shows the problem. Include the command you ran, the result you expected, the actual output, and your operating system. Use made-up data to reproduce the issue. Remove credentials and personal details before posting.

## Propose a change

1. Fork the repository and create a branch for one change.
2. Add a test that demonstrates the behavior you want. For a bug fix, check that it fails before the fix.
3. Run the checks in the [README](README.md) and update examples if the output changes.
4. In your pull request, explain who benefits and paste the commands you ran. Mention any platforms you could not test.

Small contributions are welcome. A clearer example that someone can run from a fresh checkout is a good first pull request.

## Check a reported result

Run `python -m unittest test_results -v` to check the saved counts offline. For example, the number of mismatches entering a revision must equal the number corrected plus the number that remained. Each transition must start from the previous checker's recorded digest. The tests also check totals from permutations and confirm that grouping the same trials by different attributes preserves their counts.

These checks establish internal consistency only. To reproduce a measurement, follow the commands in its study and compare the generated report to the historical file. Run the smallest example first and use a temporary directory. The experiments with third-party renderers have dependencies separate from the link checker.

## Compare a change with archived measurements

Run one [offline replay](research/recheck.py) with your current source. Python 3.10+ and Git are enough for the history example.

~~~sh
python research/recheck.py history
~~~

For a bookmark or section change, try `python research/recheck.py bookmarks headings`. Use `--help` to see the remaining studies. The larger folder and repair experiments create hundreds of thousands of temporary document pairs and can take several minutes. Only run the studies you need. Each study runs once per invocation.

For the Git checks below, start with the quick example. Each full replay compares the current reviewer with saved results, using local temporary repositories. The full grids can take tens of minutes. Run without Python optimization so the assertions actually check the controls.

| Change under review | Quick example | Full replay |
| --- | --- | --- |
| [Action options or exit policy](research/WORKFLOW.md) | `python research/workflow_replay.py` | `python research/recheck.py workflow` |
| [Index handling](research/STAGED.md) | `python research/staged_parity.py` | `python research/recheck.py staged` |
| [Bookmark tracing](research/MARKERS.md) | `python research/marker_replay.py` | `python research/recheck.py markers` |

These commands use SHA-1 repositories. Each linked study also describes a separate SHA-256 run.

The command prints a difference when scores change. Exit 0 means the selected results matched, 1 means at least one differed, and 2 means an experiment or input failed. Application file digests may differ. The comparison retains recorded experiment generator digests, examples, false alarms and misses. Matching historical scores includes reproducing [known mistakes](research/EDITED.md#a-counterexample-matters-more-than-an-average). A difference may be an improvement. Explain the change before treating it as a regression. To reproduce the historical application itself, follow the [frozen revision instructions](research/REPLAY.md).

When submitting new evidence, include the source revision, input design, run command, observed failures and any known limits. Keep existing results so that reviewers can compare improvements and regressions. Avoid adding private source documents or download caches.
