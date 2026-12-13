# Check the checker against published examples

The [CommonMark 0.31.2 specification](https://spec.commonmark.org/0.31.2/) by John MacFarlane supplies both Markdown inputs and expected HTML. The source is available under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). This repository stores only the measurement code, counts and example numbers. Download the published file separately to reproduce the comparison.

The [audit](spec_audit.py) extracts local anchor and image paths from the expected HTML with Python's HTMLParser. It compares them with local paths found in the original Markdown. Counts preserve multiplicity but ignore order, query strings, fragments and external addresses. URL paths are percent-decoded on both sides. This measures destination extraction, without checking rendering or file existence.

| Version | Exact across all 652 | Exact on 121 with a local path | Matched occurrences of 130 | Extra occurrences |
| --- | ---: | ---: | ---: | ---: |
| [Starting checker](spec-baseline.json) | 620 | 94 | 108 | 12 |
| [Paragraph and definition fixes](spec-paragraph.json) | 631 | 104 | 113 | 4 |
| [HTML and multiline definitions](spec-multiline.json) | 652 | 121 | 130 | 0 |

The 531 examples without local paths make the overall score look high. Check the second column of results before interpreting progress. An extra occurrence could cause a false warning and a missing occurrence could hide a broken link. The exact mismatch IDs in the reports map to links such as [example 524](https://spec.commonmark.org/0.31.2/#example-524).

After inspecting the examples we added support for HTML anchors, image attributes and wrapped reference definitions. The final row covers local path occurrences only, including 130 expected occurrences in the 121 positive examples. It cannot establish conformance for all Markdown. In particular, the audit ignores the rendered text and checks no headings or remote destinations.

## Reproduce the snapshots

Use Python 3.12 and a full Git clone. The audit verifies the source digest and example count, then runs offline. The optional verbose flag prints discrepancies locally. Keep the downloaded source outside the repository.

~~~sh
work=$(mktemp -d)
curl -fsSL https://raw.githubusercontent.com/commonmark/commonmark-spec/0.31.2/spec.txt -o "$work/spec.txt"
mkdir "$work/research"
cp research/spec_audit.py "$work/research/"
git show 75d3b8b9ed2b9f3646b54e0fae52e99c2413b0da:check_links.py > "$work/check_links.py"
python "$work/research/spec_audit.py" "$work/spec.txt" > "$work/baseline.json"
diff research/spec-baseline.json "$work/baseline.json"
git show f903f85fd4fc77b5247646ee87c9c752db21669b:check_links.py > "$work/check_links.py"
python "$work/research/spec_audit.py" "$work/spec.txt" > "$work/paragraph.json"
diff research/spec-paragraph.json "$work/paragraph.json"
python research/spec_audit.py "$work/spec.txt" --verbose
~~~

The specification provided an external check after the synthetic trials. Once we inspect mismatches and adapt the checker, further scores on this same file are regression results. No score here establishes broad compatibility, adoption or user impact.

## Test the boundary between examples

[The pair audit](spec_pairs.py) strips a single final newline from each published Markdown example and concatenates each ordered pair, including self-pairs, four ways. One experiment uses no delimiter, one adds a space, one adds a newline, and one adds a blank line. With 652² pairs per setting, this yields 1,700,416 joined documents.

There is no published answer key for the concatenations. We compare against the HTML rendered by markdown-it-py 3.0.0 in CommonMark mode. Treat disagreements as candidates for investigation. A changed path count is a difference between the reference result for the whole document and the sum of its fragment counts. A join-only error requires the checker to agree with the reference for each fragment individually and disagree for the combined text. The output stores case numbers and totals, so cases can be recovered without copying the source into this repository.

To rerun using the pinned source and working folder from above, install markdown-it-py 3.0.0 in an isolated Python 3.13 environment.

~~~sh
cp research/spec_pairs.py "$work/research/"
git show 8a3c797cb4516e1d30d871281bc24a065c9c1a0c:check_links.py > "$work/check_links.py"
python "$work/research/spec_pairs.py" "$work/spec.txt" "$work/joins.json"
~~~

### First combined results

All 652 fragments agreed with the reference on local path counts in isolation. Joining them produced **4,986 disagreements in 1,700,416 trials**. Each row below uses exactly the same ordered pairs of examples.

| Separator | Reference path counts changed | Checker disagreed | Missing path occurrences | Extra path occurrences |
| --- | ---: | ---: | ---: | ---: |
| None | 51,286 | 1,884 | 746 | 1,329 |
| Space | 50,339 | 1,558 | 491 | 1,231 |
| Newline | 12,502 | 1,366 | 265 | 1,321 |
| Blank line | 2,457 | 178 | 9 | 239 |

[Download the counts and example IDs](spec-pairs-first.json) or compare them with `diff research/spec-pairs-first.json "$work/joins.json"`. The error digest hashes each failing pair in ascending order as UTF-8 decimal integers separated by a comma and followed by a newline.

A blank line reduced disagreements in this test but did not eliminate them. Markdown definitions have document-wide effects, and a block can continue across blank lines. A build tool that combines Markdown fragments should check the assembled document too. These artificial joins include malformed constructs. The counts do not estimate error rates on working repositories.

## What changed when we fixed indentation?

The first audit suggested tabs at the start of a line, explicitly empty definitions and standalone HTML boundaries were causing repeat failures. We changed these together in commit `973ac2f7`. The [second audit](spec-pairs-second.json) used all the same inputs. The net decline of 2,916 disagreements does not tell us how many changes came from any individual rule.

| Separator | First disagreements | Second disagreements |
| --- | ---: | ---: |
| None | 1,884 | 923 |
| Space | 1,558 | 482 |
| Newline | 1,366 | 575 |
| Blank line | 178 | 90 |
| Total | 4,986 | 2,070 |

~~~sh
git show 973ac2f7dcee48616d277d8cca1f3fb42398221a:check_links.py > "$work/check_links.py"
python "$work/research/spec_pairs.py" "$work/spec.txt" "$work/second.json"
diff research/spec-pairs-second.json "$work/second.json"
~~~

## Track a known destination

The [sentinel experiment](sentinels.py) inserts a path absent from the specification. It varies eight link forms, twelve surrounding contexts, four indentation choices, two positions, four separators and four paths. That is 12,288 trials for each of 652 examples. We track whether the designated path occurs at all in the resulting document. The reference is the same renderer as in the pair audit.

**Present** and **absent** count agreement on the designated path. **Missing** means the checker overlooked an occurrence the renderer recognized. **Extra** means the checker saw the path where the renderer did not. **Changed** is a separate measure of how often the reference changed the presence of the path after joining. A document may contribute to both the changed count and an agreement count.

For a quick run use just the first two examples. Remove `--stop 2` to run the entire grid. The output includes marginal counts, the twelve highest error counts by example, an error signature and first discrepancies by wrapper. Each sample is ordered by example number, style, wrapper, indentation, position of the inserted example, separator and path.

~~~sh
cp research/sentinels.py "$work/research/"
python "$work/research/sentinels.py" "$work/spec.txt" "$work/small.json" --stop 2
~~~

## Count gains and losses on the same inputs

We ran the [side-by-side comparison](changes.py) using the same rendered output for both checkers. The candidate handles paragraph continuations after quote markers, restores enclosing indentation when a list dedents, and distinguishes standalone HTML declarations and closing tags. A test that expected a quote marker to be mandatory on a continuation line was changed after inspection of the reference output.

| Boundary | Fixed | Previously correct, now wrong | Both wrong |
| --- | ---: | ---: | ---: |
| None | 424 | 0 | 499 |
| Space | 426 | 0 | 56 |
| Newline | 405 | 0 | 170 |
| Blank line | 7 | 0 | 83 |
| Total | 1,262 | 0 | 808 |

[Counts and sample IDs](spec-transitions.json). The grid now contains 808 mismatches, down from 2,070. The zero regression count applies to this specific grid. We chose the changes after looking at earlier failures. A disagreement with a particular renderer needs inspection before it can be called a defect.

~~~sh
cp research/changes.py research/interactions.py research/benchmark.py "$work/research/"
git show 973ac2f7dcee48616d277d8cca1f3fb42398221a:check_links.py > "$work/previous.py"
git show b90f722b88279ab3bc36d25b567805a77cda49c4:check_links.py > "$work/check_links.py"
python "$work/research/changes.py" "$work/spec.txt" "$work/previous.py" "$work/changes.json"
diff research/spec-transitions.json "$work/changes.json"
~~~

[Compare placement order and reference labels](DIRECTION.md).

[Compare two renderers on the remaining discrepancies](RENDERERS.md).

## Placement results

The designated path changed presence in the reference output after 1,137,264 of the 8,011,776 joins. Comparing each checker to the joined reference produced the following results.

| Revision | Missing | Extra | Total disagreements |
| --- | ---: | ---: | ---: |
| [Indentation](placement-first.json) | 29,416 | 8,896 | 38,312 |
| [List continuation](placement-second.json) | 3,960 | 8,352 | 12,312 |
| [Context handling](placement-context.json) | 2,856 | 4,224 | 7,080 |
| [Nested HTML](placement-nested.json) | 2,208 | 3,480 | 5,688 |
| [Separate nested streams](placement-raw.json) | 2,208 | 3,456 | 5,664 |
| [Quoted definition](placement-quote.json) | 2,112 | 3,456 | 5,568 |

All 8,352 extra detections in the second run occurred with four spaces or a tab. Of the 3,960 missed paths, 3,888 also used one of those indentation styles. The remaining 72 came from unindented or two-space examples. This is evidence about the constructed grid. The design deliberately gives deeply indented probes substantial weight.

The first run had no disagreement with the probe placed before the published example. That finding is sensitive to the probe design. A [follow-up with reference definitions](DIRECTION.md) found failures in that direction as well.

~~~sh
git show 973ac2f7dcee48616d277d8cca1f3fb42398221a:check_links.py > "$work/check_links.py"
python "$work/research/sentinels.py" "$work/spec.txt" "$work/first-placement.json"
diff research/placement-first.json "$work/first-placement.json"
git show b90f722b88279ab3bc36d25b567805a77cda49c4:check_links.py > "$work/check_links.py"
python "$work/research/sentinels.py" "$work/spec.txt" "$work/second-placement.json"
diff research/placement-second.json "$work/second-placement.json"
~~~

## Further placement checks

The context and nested HTML versions reduced the total discrepancies, but the wrapper breakdown reveals a regression. The context version had zero errors for a bare probe. The nested HTML version had 24. The first occurred after example 156 when a blank line preceded an HTML image. This is the same unfinished-tag boundary implicated in [the other grid](RENDERERS.md#how-a-new-regression-appeared).

~~~sh
git show 8974f7bb764ebfaf07c3064829d3399e66c2a082:check_links.py > "$work/check_links.py"
python "$work/research/sentinels.py" "$work/spec.txt" "$work/context.json"
diff research/placement-context.json "$work/context.json"
git show fbc121b15c7f729188660f41289a7cc28ed64f41:check_links.py > "$work/check_links.py"
python "$work/research/sentinels.py" "$work/spec.txt" "$work/nested.json"
diff research/placement-nested.json "$work/nested.json"
~~~

The revised stream rule brought bare probes back to zero mismatches. Total extra detections fell by 24 while missing detections stayed at 2,208. Every remaining disagreement in this grid involved a probe indented by four spaces or a tab. Those groups each had 1,104 missing and 1,728 extra detections. Across both groups, the 5,664 discrepancies represent 0.071% of the full grid. That percentage depends on the chosen distribution of probes.

~~~sh
git show 1ac817a29c7e8698f01ba74def28a10e8986a1d5:check_links.py > "$work/check_links.py"
python "$work/research/sentinels.py" "$work/spec.txt" "$work/raw.json"
diff research/placement-raw.json "$work/raw.json"
~~~

## Distinguish a checker error from a renderer difference

[The placement review](placement_review.py) repeats the final rule's four-space and tab probes that came after the published example. That covers one quarter of the grid. The review compares a SHA-256 digest of all mismatch coordinates against the original full run. It also verifies the checker and generator fingerprints and the number of extra and missing probes. A mismatch causes the review to stop before writing its output.

For each disagreement we independently render the input with Pandoc using [the same batched transport](RENDERERS.md#remove-the-selection-step). The question is binary. Does this one path appear at least once? Pandoc can agree with either side. This study samples only disagreements with markdown-it-py and cannot detect cases where both the checker and markdown-it-py miss a path.

~~~sh
cp research/placement_review.py research/renderer_full.py research/batch.lua "$work/research/"
cp research/renderer_sample.py research/renderer_review.py "$work/research/"
python "$work/research/placement_review.py" "$work/spec.txt" research/placement-raw.json "$work/placement-review.json"
~~~

## A tag choice can change the result

[Replay results](placement-review.json) matched the original mismatch coordinates exactly. Only 23 of the 652 source examples participated in the 5,664 disagreements. Using the original metric limited to HTML links and images gave the following counts.

| Probe result relative to markdown-it-py | Pandoc matches the checker | Both renderers differ from the checker |
| --- | ---: | ---: |
| Missing | 2,128 | 80 |
| Extra | 2,880 | 576 |
| Total | 5,008 | 656 |

Treat those 656 as a review queue. The HTML tag used to display a resource can change the classification. For example, try these two commands with Pandoc 3.1.11.1.

~~~sh
printf '%s\n' '![sample](manual.md)' | pandoc --sandbox -f commonmark -t html
printf '%s\n' '![sample](manual.png)' | pandoc --sandbox -f commonmark -t html
~~~

The first produces an `embed` element, while the second produces an `img` element. Both name the requested file in `src`. A metric limited to `a` and `img` loses the first file. This affects conclusions about whether a resource was retained even when the original count was computed correctly.

[The media control](media_test.py) checks each selected coordinate again in two ways. First it counts `embed` sources in both renderers without changing the input. Then it replaces just the probe's `.md` suffix with `.png` and applies the original metric. It checks both the selection digest and the original per-case classifications before writing output. The PNG inputs are paired controls selected by their Markdown counterparts. They are not a random sample of all image links.

~~~sh
diff research/placement-review.json "$work/placement-review.json"
cp research/media_test.py "$work/research/"
python "$work/research/media_test.py" "$work/spec.txt" research/placement-review.json "$work/media.json"
~~~

## The paired media result

[Both controls](media.json) produced identical path-presence decisions on **every one of the 5,664 selected cases**. The checker and markdown-it-py kept their decisions throughout. Pandoc's recorded decision changed in 592 cases under either control.

| Measurement | Pandoc matches the checker | Both renderers differ from the checker |
| --- | ---: | ---: |
| Count links and images on original input | 5,008 | 656 |
| Include embedded files on original input | 5,568 | 96 |
| Use a PNG probe and count links and images | 5,568 | 96 |

The net decline of 560 hides two changes. Of the original 656 candidates, 576 dropped out and 80 remained. Another 16 entered the review queue when the metric counted an embedded resource that had been omitted. All 96 remaining cases missed a link after [example 218](https://spec.commonmark.org/0.31.2/#example-218). They share one document boundary repeated across two quote forms, two indentation styles, four paths and six probe styles.

The original HTML metric was consistent with its stated scope. Treating that score as a measure of every retained file would have misdirected the investigation. Always inspect the actual output element when renderers appear to disagree about a resource.

~~~sh
diff research/media.json "$work/media.json"
~~~

The [quoted-definition experiment](QUOTES.md) follows those 96 cases through an independent variation grid, a focused parser change and a paired replay of the original placements.
