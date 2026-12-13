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

The [checker](check_links.py) scans UTF-8 Markdown files ending in .md. It checks inline and reference-style links and images relative to their page. A leading slash starts at the scanned folder. Paths outside that folder are flagged. External URLs and heading anchors are skipped. No network requests are made.

The checker reads each paragraph as a unit. Labels, code spans and link titles can cross a line break. It reports the opening line of each link. A linked image checks both files, with the outer link first. For example, the following markup checks both the guide and its thumbnail.

~~~md
[![Preview](thumb.png)](guide.md)
~~~

It handles balanced parentheses, common fences and a destination starting on the next line. It recognizes full, collapsed and shortcut references with a definition on one line or a destination on the line below its label. For example, both links below resolve to the same file.

~~~md
[Read the guide][guide] or open [guide][].

[guide]: CONTRIBUTING.md
~~~

The first definition wins. Reports point to each use, so an unused definition produces no warning. The checker buffers one document at a time. It skips fenced examples inside common lists and block quotes and ignores common HTML blocks. Complex nesting, multiline definition titles and arbitrary HTML have limited support. For instance, this reference can put its path on a separate line.

~~~md
See [instructions][guide].

[guide]:
  CONTRIBUTING.md
~~~

## Why the order of characters matters

~~~md
[guide](manual.md)`x`
[guide]`x`(manual.md)
~~~

Only the first line should trigger a file check. The old checker reported both. See [the paired experiment and its limits](research/README.md) for the fix, 2,097,152 generated cases and a follow-up that fixed all 227 reference-style failures in that test.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [test cases](test_links.py). When reporting a parsing issue, include the shortest Markdown example that reproduces it and the destinations you expected.

[MIT license](LICENSE). This independent project has no official affiliation with OpenAI.
