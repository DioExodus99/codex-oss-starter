# Codex OSS Starter

Catch broken documentation links before merging a change. This independent starter pairs a small offline Python checker with [instructions for Codex](AGENTS.md) and a [pull request template](.github/pull_request_template.md).

## Try it

Use Python 3.10 or later. The checker uses only the standard library. From a terminal, run

```sh
git clone https://github.com/DioExodus99/codex-oss-starter.git
cd codex-oss-starter
python check_links.py .
python -m unittest -v
```

On Windows, you can replace `python` with `py`. To check another project, run `python check_links.py "../my-project"` from this folder.

If a guide still points to a deleted image, the checker prints the source file, line number and target. For example,

```text
docs/guide.md:2: missing: fig.png
```

Fix the path or restore the image, then rerun the command. Exit codes are 0 for a clean scan, 1 for reported problems and 2 for invalid arguments. Check the file count to confirm the scan covered your docs.

## What it checks

The [checker](check_links.py) scans UTF-8 Markdown files ending in .md. It checks simple inline links and images relative to their page. A leading slash starts at the scanned folder. Paths outside that folder are flagged. External URLs and heading anchors are skipped. No network requests are made.

This is a lightweight pattern matcher. It skips common inline code and fenced examples, but complex Markdown can produce false positives or missed links. Reference links, HTML and nested parentheses are outside its scope.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [test cases](test_links.py). A useful next improvement would be checking reference-style links with a regression test.

[MIT license](LICENSE). This independent project has no official affiliation with OpenAI.
