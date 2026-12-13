# When does a link disappear?

[Start with the findings across studies](RESULTS.md). This page covers the original experiments on inline and reference links.

Both versions extracted the same ordered destinations as a reference parser on three real READMEs. Moving one piece of text exposed a bug that all three files missed.

~~~md
[guide](manual.md)`x`
[guide]`x`(manual.md)
~~~

Only the first line links to a file. The original checker deleted inline code before looking for links. That operation made the lines identical, so it could invent a missing-file warning on the second line. The revised checker skips code in place. It also tracks balanced parentheses so a file like `draft(v2).md` stays visible.

## Three experiments

**1. Unmodified documents.** Both versions matched the ordered destination lists on all three files, including repeats and external destinations. The counts below describe extraction only. We did not test whether the files exist or the pages render correctly on GitHub.

| README at tested commit | Destination occurrences | Distinct local destinations within file |
| --- | ---: | ---: |
| [the-question-tree](https://github.com/DioExodus99/the-question-tree/blob/5f8a67c8894cf5900981a07586a66b0e6ea3da57/README.md) | 12 | 12 |
| [human-ai-perspective-interpretation](https://github.com/DioExodus99/human-ai-perspective-interpretation/blob/4cb1f4a9432f11373780d3f8a6ad32e5fbefd8bf/README.md) | 36 | 29 |
| [unbounded-aspect-dynamics](https://github.com/DioExodus99/unbounded-aspect-dynamics/blob/5cafcd80c03b203b7bef007f03f1c64f30816935/README.md) | 197 | 186 |
| Total | 245 | 227 |

**2. Paired changes.** For each local destination we generated five pairs of snippets. Both members contain exactly the same characters with the same frequencies. Four rearrangements turn a link off. One moves a newline and should preserve the link. A pass requires both outputs to agree with the independent parser. We checked the character counts and expected behavior with assertions in [probes.py](probes.py).

| Change | Baseline pairs correct | Revised pairs correct |
| --- | ---: | ---: |
| Move code into the gap between label and path | 0/227 | 227/227 |
| Move link into a double-backtick example | 0/227 | 227/227 |
| Shift newline to just after opening parenthesis | 0/227 | 227/227 |
| Move link into a multiline HTML comment | 0/227 | 227/227 |
| Move a space to invalidate a reference definition | 0/227 | 0/227 |
| Total | 0/1,135 | 908/1,135 |

[Baseline pairs](pairs-before.json) · [First revision](pairs-after.json)

**Follow-up on reference links.** The first revision above missed valid references such as `[guide][x]` followed after a blank line by `[x]: manual.md`. The next version collects definitions before resolving uses. All 227 valid and invalid definition pairs now agree with the reference parser. The other 908 pairs still pass, bringing the result to **1,135/1,135**. All three original documents still match. These were known cases used during development. The single-line definition rule does not cover every Markdown document.

[Follow-up data by project](pairs-references.json)

**3. Generated grid.** The [generator](benchmark.py) crosses 16 contexts, 8 labels, 8 title or spacing choices, 8 prefixes, 16 stems, 8 suffixes and 2 link types. Every snippet is parsed independently in CommonMark mode by markdown-it-py 3.0.0. We normalize checker URLs with the same library and compare ordered destination lists, including empty lists. Each row below counts documents once.

| Outcome | Baseline | Revised |
| --- | ---: | ---: |
| Exact | 1,104,128 (52.65%) | 2,097,152 (100%) |
| Fewer destinations | 790,144 | 0 |
| Extra destinations | 168,960 | 0 |
| Same count, different output | 33,920 | 0 |

[Baseline by context](before.json) · [Revised by context](after.json)

**Limits.** These are development tests. We inspected failures and changed the checker before scoring it again. Millions of related inputs share a small number of templates. The three documents share an owner. These scores cannot estimate accuracy across GitHub, independent adoption, or maintenance impact. The reference parser covers a different scope from GitHub's renderer. A useful next validation would freeze the checker and compare it on independently selected projects with maintainer-reviewed discrepancies.

## Replay

Run from the repository root with Python 3.10+ in a disposable virtual environment. Only the experiments need markdown-it-py. The commands below use a POSIX shell. The reference stage writes a fresh cache so both runs use identical expectations.

```sh
python -m pip install markdown-it-py==3.0.0
work=$(mktemp -d)
mkdir -p "$work/base/research" "$work/docs"
git show 72521ea65398afd87ea0b02ada6f7c99ce351968:check_links.py > "$work/base/check_links.py"
cp research/*.py "$work/base/research/"
python research/benchmark.py reference "$work/cache"
python "$work/base/research/benchmark.py" score "$work/cache" > "$work/before.json"
python research/benchmark.py score "$work/cache" > "$work/after.json"
diff research/before.json "$work/before.json"
diff research/after.json "$work/after.json"
```

For the paired tests, obtain the three pinned README files from the table and place each in the temporary docs directory as its repository name followed by .md. These optional commands fetch only those public snapshots. The checker and experiments run offline.

```sh
curl -fsSL https://raw.githubusercontent.com/DioExodus99/the-question-tree/5f8a67c8894cf5900981a07586a66b0e6ea3da57/README.md -o "$work/docs/the-question-tree.md"
curl -fsSL https://raw.githubusercontent.com/DioExodus99/human-ai-perspective-interpretation/4cb1f4a9432f11373780d3f8a6ad32e5fbefd8bf/README.md -o "$work/docs/human-ai-perspective-interpretation.md"
curl -fsSL https://raw.githubusercontent.com/DioExodus99/unbounded-aspect-dynamics/5cafcd80c03b203b7bef007f03f1c64f30816935/README.md -o "$work/docs/unbounded-aspect-dynamics.md"
export LC_ALL=C
python "$work/base/research/probes.py" "$work/docs/"*.md > "$work/pairs-before.json"
mkdir -p "$work/first/research"
git show 5eefdac34edc47ab1cd6c5b8fa46f0e9f5756209:check_links.py > "$work/first/check_links.py"
cp research/*.py "$work/first/research/"
python "$work/first/research/probes.py" "$work/docs/"*.md > "$work/pairs-after.json"
python research/probes.py "$work/docs/"*.md > "$work/pairs-references.json"
diff research/pairs-references.json "$work/pairs-references.json"
diff research/pairs-before.json "$work/pairs-before.json"
diff research/pairs-after.json "$work/pairs-after.json"
```

[Follow the next study of 24 Markdown contexts](INTERACTIONS.md).

[Compare local paths against published CommonMark examples](SPEC.md).
