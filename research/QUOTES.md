# When is an indented link live?

These examples differ by one blank line.

~~~md
> [ref]: notes.md
    > [Read](guide.md)
~~~

~~~md
> [ref]: notes.md

    > [Read](guide.md)
~~~

Pandoc 3.1.11.1 and markdown-it-py 3.0.0 both retain the link in the first document. They treat the second link as code. The checker previously treated both as code. After a reference definition inside a quote, it now allows an immediately following indented quote marker to continue the paragraph. Keeping the empty line remains a simple way for authors to distinguish examples from live instructions.

## How we found the issue

A [paired media control](SPEC.md#the-paired-media-result) reduced thousands of placement disagreements to 96 cases with matching renderer decisions. They all involved the boundary after one published example. We then built [an independent set of variations](quote_test.py) with new inputs around that boundary. This follow-up was designed after inspecting the original failures.

| Variable | Values |
| --- | ---: |
| Starting block, including four definition forms and three controls | 7 |
| Opening quote depth, zero through three | 4 |
| Number of newlines between blocks | 3 |
| Indentation patterns with spaces or tabs | 10 |
| Prefix before the link | 6 |
| Link form | 6 |

The image control uses a PNG path. The other probes use Markdown paths. We compare the presence of the designated path in links or images regardless of how the rest of the document renders.

## Observations

[All 30,240 inputs](quote-results.json) were evaluated with both checker revisions and both renderers. Where the renderers agreed, both checkers matched in 25,992 cases and only the revised checker matched in 1,296 cases. No decision changed away from agreement. There were 2,952 inputs where the renderers differed, and the change left those decisions untouched. Each of the four definition forms contributed 324 corrections. The three controls contributed none.

This experiment checks a narrowly defined behavior. The conditions share templates. A count of 1,296 corrections says nothing about how often authors write such documents.

## Reproduce

Use Python 3.13, markdown-it-py 3.0.0 and Pandoc 3.1.11.1 with Lua support. All inputs are generated locally. Use a full clone with the following commands.

~~~sh
work=$(mktemp -d)
mkdir "$work/research"
cp research/*.py research/batch.lua "$work/research/"
git show 6d7f9ab19b8be1120e586fa69438fdc01584edd8:check_links.py > "$work/previous.py"
git show 74b062b901ac2979c3193ac39245bd25e9c123f3:check_links.py > "$work/check_links.py"
python "$work/research/quote_test.py" "$work/previous.py" "$work/result.json"
diff research/quote-results.json "$work/result.json"
~~~

## Compare the individual corrections

The full [placement replay](placement-quote.json) reduced misses from 2,208 to 2,112. Extra detections stayed at 3,456. Because a correct total can conceal regressions, we compared [individual mismatches](placement-delta.json) across the two revisions using [a paired audit](placement_delta.py). The audit recomputes the SHA-256 signatures of the discrepancy coordinates from both complete grids. It restricts replay to the two indentation patterns and one placement direction that contain every disagreement. A run fails if the restricted replay cannot reproduce either complete signature.

Of 5,664 distinct coordinates with a disagreement in at least one revision, exactly 96 gained a detection. They all followed example 218. No previously passing coordinates became failures. On the remaining 5,568 disagreements, the renderers split on whether the path should be present when embedded resources are counted. The checker's decision stayed the same in every one. This analysis cannot evaluate shared errors outside the disagreement set.

The [652 published examples](spec-quote.json) still yielded 130 matched path occurrences with zero extras. A separate [paired comparison of 1,700,416 joined examples](changes6.json) retained the same 618 disagreements with markdown-it-py, with zero fixes and zero regressions in that particular grid. The 2,097,152-input inline regression grid reproduced its [earlier results](after.json). The tests measure different properties, so their trial counts should be kept separate.

## Replay the grids

Use [the pinned specification source](SPEC.md#reproduce-the-snapshots) and the temporary directory from this page. Set `spec` to the path of the downloaded CommonMark 0.31.2 source text. This comparison uses the same earlier parser as the media experiment, before the anchor counting change.

~~~sh
git show 1ac817a29c7e8698f01ba74def28a10e8986a1d5:check_links.py > "$work/previous.py"
python "$work/research/spec_audit.py" "$spec" > "$work/spec.json"
diff research/spec-quote.json "$work/spec.json"
python "$work/research/changes.py" "$spec" "$work/previous.py" "$work/changes6.json"
diff research/changes6.json "$work/changes6.json"
python "$work/research/sentinels.py" "$spec" "$work/placements.json"
diff research/placement-quote.json "$work/placements.json"
python "$work/research/placement_delta.py" "$spec" "$work/previous.py" research/placement-raw.json "$work/placements.json" "$work/delta.json"
diff research/placement-delta.json "$work/delta.json"
~~~
