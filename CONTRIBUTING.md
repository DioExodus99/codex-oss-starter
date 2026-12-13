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

When submitting new evidence, include the source revision, input design, run command, observed failures and any known limits. Keep existing results so that reviewers can compare improvements and regressions. Avoid adding private source documents or download caches.
