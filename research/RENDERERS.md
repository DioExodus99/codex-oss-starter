# Which parser should a maintainer trust?

Two Markdown engines can select different files from the same source. Consider this synthetic example.

~~~md
[ref][bad[name]]

[ref]: file.md
~~~

With markdown-it-py 3.0.0 in CommonMark mode, the local destination list is empty. Pandoc 3.1.11.1 in CommonMark mode and our list revision include `file.md`. A nested pair of brackets changes whether the second token is treated as a reference label and whether the first can be read on its own. See the [reference link rules](https://spec.commonmark.org/0.31.2/#reference-links). Keep a concrete example like this when reporting a mismatch and specify the renderer.

## Review only the discrepancies

From the [joined example grid](SPEC.md), select all 808 inputs where our list revision and markdown-it-py had different local path counts. Run Pandoc separately on each of those inputs, using its CommonMark reader and HTML writer. Extract paths with the same HTML parser and compare multisets. The published CommonMark source is by John MacFarlane, licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

| Join | Both renderers agree | Pandoc matches checker | Three distinct results |
| --- | ---: | ---: | ---: |
| Adjacent | 98 | 317 | 84 |
| Space | 7 | 49 | 0 |
| Newline | 98 | 72 | 0 |
| Blank line | 5 | 78 | 0 |
| Total | 208 | 516 | 84 |

[Full review counts](review-list.json) include sample example numbers, participation counts and a digest of failing pairs and classifications. When both engines agree we prioritize the discrepancy for investigation. Agreement does not prove correctness. The two engines can share a mistake, and the checker deliberately implements a limited dialect.

**Selection matters.** The 808 inputs were chosen because one engine disagreed with us. The table cannot rank the two engines on arbitrary Markdown. In particular, it provides no information about cases where markdown-it-py and our tool agree but Pandoc differs.

## Check a sample without filtering on outcomes

[The second procedure](renderer_sample.py) draws eight distinct right-hand examples per left example and separator. It uses a deterministic seed for each stratum. This yields 20,864 comparisons regardless of which tools agree. It also measures each tool against the 652 published HTML outputs in isolation. The checker version in this second study includes multiline reference changes. The two study designs and versions differ, so their percentages should not be compared as a trend.

## Reproduce

Use the temporary working directory and pinned specification from [the specification audit](SPEC.md), Python 3.13, markdown-it-py 3.0.0 and Pandoc 3.1.11.1. The optional renderer studies invoke the local Pandoc executable in sandbox mode. The normal checker requires none of these extra packages.

~~~sh
cp research/spec_audit.py research/spec_pairs.py research/renderer_review.py research/renderer_sample.py "$work/research/"
git show b90f722b88279ab3bc36d25b567805a77cda49c4:check_links.py > "$work/check_links.py"
python "$work/research/renderer_review.py" "$work/spec.txt" "$work/review.json"
diff research/review-list.json "$work/review.json"
git show 0e0e04ac9cdf4c69ee1acf07e729b84c1cacb4a9:check_links.py > "$work/check_links.py"
python "$work/research/renderer_sample.py" "$work/spec.txt" "$work/sample.json"
~~~

## After the definition and heading fixes

The next checker, `0e0e04ac`, handles underlined headings, line breaks inside reference labels and paths ending in backslashes. Of the 1,700,416 joined examples, 154 gained agreement with markdown-it-py and 38 lost it. That leaves 692 differences. Of these, the two renderers agreed against the checker in 70 and Pandoc agreed with the checker in 622.

[Side-by-side transitions](changes2.json) · [Second review](review2.json)

The 38 regressions matter even though the net result improved. For example, try concatenating examples 203 and 637 with no separator. The reference definition ends with a backslash and a continued line. Pandoc matches the updated checker. The two engines differ about which paths are emitted. We kept the regression in the counts.

~~~sh
git show b90f722b88279ab3bc36d25b567805a77cda49c4:check_links.py > "$work/previous.py"
git show 0e0e04ac9cdf4c69ee1acf07e729b84c1cacb4a9:check_links.py > "$work/check_links.py"
cp research/changes.py research/interactions.py research/benchmark.py "$work/research/"
python "$work/research/changes.py" "$work/spec.txt" "$work/previous.py" "$work/changes2.json"
python "$work/research/renderer_review.py" "$work/spec.txt" "$work/review2.json"
diff research/changes2.json "$work/changes2.json"
diff research/review2.json "$work/review2.json"
~~~

## Outcome-independent sample results

The [sampled comparisons](renderer-sample.json) use the definition revision, `0e0e04ac`. All three implementations matched the expected local path counts on all 652 individual examples. In the 20,864 sampled joins, all three agreed on 20,856. Only markdown-it-py differed in seven. Only Pandoc differed in one. The checker did not disagree with a consensus in this sample. Of the 5,981 joins where at least one renderer found a local path, the three agreed on 5,973.

This sample contained none of the 70 disagreements with both renderers found by the exhaustive review of that revision. Sampling alone can hide rare failures even with more than twenty thousand trials. The sample was designed after exploring the full grid. It is a diagnostic comparison, not blind validation on new projects.

Compare the output of the sample command above using `diff research/renderer-sample.json "$work/sample.json"`.

## Recheck after handling list boundaries and quote continuation

On commit `8974f7bb`, [74 more joins gained agreement](changes3.json) with markdown-it-py and none lost it. We [reviewed the remaining 618](review3.json) with Pandoc. In all 618, Pandoc matched the checker on path counts. That leaves no case on this grid where the checker disagrees with both renderers at that revision.

The selected review did not run Pandoc on every input on which markdown-it-py agreed with the checker. We cannot conclude that the checker matches Pandoc everywhere. This result also does not imply correct rendering, complete Markdown support or correct file existence checks.

~~~sh
git show 0e0e04ac9cdf4c69ee1acf07e729b84c1cacb4a9:check_links.py > "$work/previous.py"
git show 8974f7bb764ebfaf07c3064829d3399e66c2a082:check_links.py > "$work/check_links.py"
python "$work/research/changes.py" "$work/spec.txt" "$work/previous.py" "$work/changes3.json"
python "$work/research/renderer_review.py" "$work/spec.txt" "$work/review3.json"
diff research/changes3.json "$work/changes3.json"
diff research/review3.json "$work/review3.json"
~~~

## How a new regression appeared

A later change reset the raw HTML parser at every block. That allowed an unfinished HTML tag followed by a list containing an image to be handled correctly, but [nine previously correct joins changed](changes4.json). They combined examples 156–158 with 21, 31 or 162 across a blank line. Both renderers omitted the same path that the checker included.

In the revised rule, consecutive top-level HTML shares a parser across blank lines. A list, quote or intervening content separates the streams. For instance, in this synthetic case the unfinished start tag absorbs the second tag in the rendered stream.

~~~md
<div id="unfinished"
text

<a href="sample.md">
~~~

Prefix the last line with a list marker or a block quote marker, and both renderers expose the link again. Ideally the author would also repair the malformed HTML. The link checker is not an HTML validator.

~~~sh
git show 8974f7bb764ebfaf07c3064829d3399e66c2a082:check_links.py > "$work/previous.py"
git show fbc121b15c7f729188660f41289a7cc28ed64f41:check_links.py > "$work/check_links.py"
python "$work/research/changes.py" "$work/spec.txt" "$work/previous.py" "$work/changes4.json"
diff research/changes4.json "$work/changes4.json"
~~~

## Replay after separating nested HTML

[The paired comparison](changes5.json) found nine corrections at the blank-line boundary and no newly disagreeing pairs across 1,700,416 joins. That reverses all nine regressions reported above. The [second-renderer check](review5.json) returned the same discrepancy IDs and classifications as the earlier context revision, with 421 adjacent, 47 space, 72 newline and 78 blank-line disagreements. Pandoc matched the checker on each of these 618 inputs. The original 2,097,152-case [inline regression test](README.md) also reproduced its stored results.

~~~sh
git show fbc121b15c7f729188660f41289a7cc28ed64f41:check_links.py > "$work/previous.py"
git show 1ac817a29c7e8698f01ba74def28a10e8986a1d5:check_links.py > "$work/check_links.py"
python "$work/research/changes.py" "$work/spec.txt" "$work/previous.py" "$work/changes5.json"
python "$work/research/renderer_review.py" "$work/spec.txt" "$work/review5.json"
diff research/changes5.json "$work/changes5.json"
diff research/review5.json "$work/review5.json"
~~~

## Remove the selection step

[The full comparison](renderer_full.py) sends all the joined documents to Pandoc, regardless of the result from the first renderer. To reduce startup overhead it uses [a Lua filter](batch.lua) to transport 652 separate inputs as numbered JSON blocks. Each input has its own CommonMark read and HTML write. The program verifies the order of the outputs and checks the extracted paths from each of the 652 original examples against an individual Pandoc process before scoring joins. All inputs come from the pinned specification.

A pair can be positive if either renderer includes a local path. We record these counts separately. The sampled column recreates the same eight right-hand IDs per stratum as the smaller study on the current checker revision. Its counts are a subset of the full grid.

~~~sh
cp research/renderer_full.py research/batch.lua "$work/research/"
python "$work/research/renderer_full.py" "$work/spec.txt" "$work/full.json" --limit 2
~~~

Omit `--limit 2` to evaluate all left-hand examples. Use Pandoc 3.1.11.1 with Lua support and the versions of Python and markdown-it-py listed above.

## Full grid using the Lua API

[The exhaustive comparison](renderer-full.json) used checker `1ac817a2` and the same link and image metric as the earlier checks. Pandoc processed each joined input through its **Lua API**, without appending a final newline. The earlier selective review used its command-line interface. That distinction affected the HTML in some cases.

| Join | All three agree | Only markdown-it-py differs | Only Pandoc Lua differs |
| --- | ---: | ---: | ---: |
| Adjacent | 424,669 | 421 | 14 |
| Space | 425,043 | 47 | 14 |
| Newline | 425,001 | 72 | 31 |
| Blank line | 425,020 | 78 | 6 |
| Total | 1,699,733 | 618 | 65 |

Of 1,700,416 joined documents, 486,976 contained at least one local path in either rendered output. All three agreed on 486,293 of those positive inputs. In this grid the checker always matched at least one renderer. This cannot establish that one of them was correct, especially because both renderers share the same path extraction code. The [separate placement study](SPEC.md#the-paired-media-result) shows how which HTML elements count can affect an interpretation.

To reproduce, use the [same versions and specification download](SPEC.md#reproduce-the-snapshots). The full comparison stores one digest per join type so independently completed parts can be checked against a single pass.

~~~sh
cp research/*.py research/batch.lua "$work/research/"
git show 1ac817a29c7e8698f01ba74def28a10e8986a1d5:check_links.py > "$work/check_links.py"
python "$work/research/renderer_full.py" "$work/spec.txt" "$work/full.json"
diff research/renderer-full.json "$work/full.json"
~~~

## Can the entry point change a path count?

For examples 156 and 21 joined with a blank line, the command-line renderer omitted a path that the Lua run included. The first input ends in an unfinished tag. A paragraph tag added by the Lua render changes what the downstream HTML parser can see. Adding a trailing newline to the same Lua input eliminated the discrepancy for this pair.

[The entry-point test](transport.py) takes every left-hand example, all four separators and seven right-hand examples selected after inspecting the discrepancy list. For each input we compare the command line, the Lua API and the Lua API with one added newline. The seven right-hand IDs are 21, 31, 162, 195, 211, 642 and 643. The 18,256 comparisons measure sensitivity within the selected families. They do not constitute a full command-line run.

~~~sh
python "$work/research/transport.py" "$work/spec.txt" "$work/transport.json"
~~~

## Final newline control

[Across the 18,256 comparisons](transport.json), the Lua call on the original input differed from the command line six times. Adding a newline to the Lua input brought the count to zero. Each difference involved a blank-line join between one of examples 156–158 and either 21 or 31. The matrix includes example 162 as a control, which did not show this difference.

In the selected families, the number of cases where only the Pandoc output differed from the other two decreased from 61 to 55. The other four Pandoc-only disagreements from the complete grid fell outside these families. We cannot assume that the two entry points agree on all other inputs. The unmodified Lua results remain in the full table to make this limitation visible.

~~~sh
diff research/transport.json "$work/transport.json"
~~~
