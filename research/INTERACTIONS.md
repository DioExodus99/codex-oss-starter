# When correct links appear in the wrong context

Can moving a link across a Markdown boundary change which files a maintainer should check? We compare the ordered list of destinations against markdown-it-py 3.0.0 in CommonMark mode. Each of the 24 families in [interactions.py](interactions.py) makes a control and an edited document. A pair passes only when both lists agree with the reference on both documents. This is a deliberately difficult development suite.

For example, the link in the first snippet should be checked. In the second it belongs to an example in a list.

~~~~md
[guide](manual.md)
~~~~

~~~~md
- ```md
  [guide](manual.md)
  ```
~~~~

The test families cover definition layout, paragraph boundaries, block quotes, lists, HTML, inline code, images and nested labels. They include negative controls where the original checker is expected to work. A linked image may be extracted in the opposite order from its parent link. An empty destination may have no file to check. Both count as strict parser discrepancies even when the eventual set of files is identical.

## Repeat the comparison

Use Python 3.13 and markdown-it-py 3.0.0 in an isolated environment. Start in the project root. Use a normal clone with the history available.

~~~sh
work=$(mktemp -d)
git show 75d3b8b9ed2b9f3646b54e0fae52e99c2413b0da:check_links.py > "$work/base.py"
python research/interactions.py "$work/base.py" "$work/report.json" --pairs 128
~~~

For each family, `both` counts passing pairs on both versions, `fixed` counts gains, `lost` counts regressions and `neither` counts shared failures. Absent cells are zero. Examples contain source, expected output and mismatching output. A miss shows the candidate, a fix shows the baseline. Output includes hashes of both checkers and the generator. Each completed round replaces the report with cumulative counts.

A seeded draw is a trial. Draws use replacement, and related inputs share templates. They do not represent independent projects, unique bugs, or observed user behavior.

## Does success survive a join?

The [composition test](composition.py) picks two fragments independently and checks each fragment and their concatenation against the reference parser. Each ordered pair of families appears equally often. Separators are an empty string, a space, a single newline and a blank line. Half the time, by random draw, the generator removes fixed prose at the join. The other outer edges stay untouched.

A one-round smoke test runs 24 × 24 × 4 × 2 = 4,608 trials. Increase `--per-cell` and `--rounds` for a longer run. Use `--first` to start a disjoint range of seed numbers.

~~~sh
python research/composition.py "$work/base.py" "$work/join.json" --per-cell 2
~~~

- **changed_meaning** counts cases where the reference itself changes its destination list when the pieces meet. This can happen legitimately when a definition in one fragment resolves a reference in another.
- **both_parts_correct** counts trials where both fragments match the reference on their own in the candidate. **join_error** counts strict failures after joining among those trials.
- **strict** compares ordered destinations. **paths** compares multisets of local URL paths after percent decoding, ignoring query, fragment, order, empty paths and external URLs. It preserves duplicate occurrences. The test does not access a real filesystem.
- **join_path_error** restricts join errors to differences in these path counts. **missing_occurrences** and **extra_occurrences** count individual path differences across all joins.
- **path_errors** is a square matrix of candidate errors with left families on rows and right families on columns, in the listed order. Each cell sums over all four separators. Examples pair the error status and left family with the separator, right family and a sample of the two fragments, expected list, old output and new output.

We grade a joined document against its own reference parse. Assuming concatenation preserves meaning would incorrectly label many successes as failures.

### A failure that needed two fragments

The first paragraph checker, commit `243e0680`, missed the first use of the second label below. A line that looks like a definition can turn back into prose if its next line is invalid. In this example the final definition resolves two occurrences.

~~~md
[x]:
  bad "title" [ref][x]

[x]: ok
~~~

The checker now looks ahead without discarding either line on a failed definition. Two regression tests check for the label becoming a link again at a blank line and at end of input. A separate test checks that a thematic break cannot be consumed as a destination.

## Recorded runs

These numbers are paired draws, not counts of distinct documents. The random generator reuses the same grammatical forms. Both checkers ran against the same reference implementation. Some errors change only order or include an empty target.

1. [Starting snapshot](contexts-start.json). The starting checker passed 2,949,120 of 7,864,320 pairs. Nine families always passed. The other fifteen failed throughout this grid. The family split tells us much more than the total because it identifies 15 specific conditions to examine.
2. [Composition pilot](join-pilot.json). The paragraph checker passed all 442,368 checks of the two isolated fragments, yet missed a path occurrence on 60 joins. Of those errors, 47 were regressions against the initial version and 13 were shared. The reference changed its interpretation at 76,092 joins. These are separate quantities. Most changes in meaning were handled correctly.

The pilot used the same 24 families, with each ordered family pairing sampled 192 times per separator. Its failure cases motivated the lookahead fix. To reproduce the historical runs in a full checkout with the environment above, run from the root.

~~~sh
work=$(mktemp -d)
mkdir -p "$work/run/research"
cp research/interactions.py research/composition.py research/benchmark.py "$work/run/research/"
git show 75d3b8b9ed2b9f3646b54e0fae52e99c2413b0da:check_links.py > "$work/base.py"
cp "$work/base.py" "$work/run/check_links.py"
python "$work/run/research/interactions.py" "$work/base.py" "$work/start.json" --rounds 80 --pairs 4096
diff research/contexts-start.json "$work/start.json"
git show 243e068060c2029a52a4da26fcfc5dc8091fe615:check_links.py > "$work/run/check_links.py"
python "$work/run/research/composition.py" "$work/base.py" "$work/pilot.json" --first 100 --rounds 12 --per-cell 16
diff research/join-pilot.json "$work/pilot.json"
~~~

## Replay the 60 misses

[The updated checker](join-replay.json) repaired all 60 missing occurrences with no new disagreements on the 442,368 pilot trials. The old checker in this comparison is the first paragraph implementation, not the initial project. The comparison uses exactly the same randomly generated inputs and reference parser as the pilot. This is a regression check.

~~~sh
git show 243e068060c2029a52a4da26fcfc5dc8091fe615:check_links.py > "$work/paragraph.py"
git show 64dcb9e228de699c9fd8738b59126ae54dc7383d:check_links.py > "$work/run/check_links.py"
python "$work/run/research/composition.py" "$work/paragraph.py" "$work/replay.json" --first 100 --rounds 12 --per-cell 16
diff research/join-replay.json "$work/replay.json"
~~~

## Full scale and new seeds

- [Controlled replay](contexts-paragraph.json). The paragraph revision matched all 7,864,320 pairs from the starting grid. It preserved 2,949,120 passing pairs and changed 4,915,200 from failing to passing. There are still only 24 base families.
- [New seed range](join-fresh.json). The wrapped-definition revision matched all 7,077,888 joined trials from seeds 5000–5047. The initial checker matched 3,665,427 on ordered lists and 4,077,969 on path counts. The reference changed its interpretation at 1,219,204 joins. Every cell got 3,072 draws per separator. No trials from the pilot seed range were counted in this run.

Both comparisons reuse the grammar we designed during development. A perfect score here coexists with disagreements on [joined published examples](SPEC.md). Even novel draws from a narrow generator can miss real classes of errors.

~~~sh
git show 243e068060c2029a52a4da26fcfc5dc8091fe615:check_links.py > "$work/run/check_links.py"
python "$work/run/research/interactions.py" "$work/base.py" "$work/full.json" --pairs 4096 --rounds 80
diff research/contexts-paragraph.json "$work/full.json"
git show 64dcb9e228de699c9fd8738b59126ae54dc7383d:check_links.py > "$work/run/check_links.py"
python "$work/run/research/composition.py" "$work/base.py" "$work/fresh.json" --first 5000 --per-cell 64 --rounds 48
diff research/join-fresh.json "$work/fresh.json"
~~~
