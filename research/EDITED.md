# When the instructions move and change

Can a reviewer still recognize a moved section after someone changes a sentence? [Try the two guides](../README.md#follow-a-section-through-small-edits) or rerun [the synthetic experiment](edited_moves.py). This test scores mappings between section anchors. It does not score individual links or measure how often real manuals have these problems.

## Design

We gave eight topics identical Setup headings and tried all 40,320 orderings in each of eleven conditions. Every comparison used the same two inputs for both settings. The expected answer comes from topic IDs before we generate Markdown. For a normal permutation the expected number of moves across all orders is seven times 40,320, since one position stays fixed on average. Two controls keep every topic in place and move only the supporting lines.

The default matches an unchanged body and normalized heading or a unique explicit marker. The optional setting also matches distinctive unchanged lines. We used no training data. These deliberately simple cases test the rule at its boundaries.

## Results per condition

| Change | Expected moves | Default correct | With `--follow-edits` correct | With option missed | With option false |
| --- | ---: | ---: | ---: | ---: | ---: |
| Identical body | 282,240 | 282,240 | 282,240 | 0 | 0 |
| Stable explicit marker, edited body | 282,240 | 282,240 | 282,240 | 0 | 0 |
| Replace one of three lines | 282,240 | 0 | 282,240 | 0 | 0 |
| Add one line to two | 282,240 | 0 | 282,240 | 0 | 0 |
| Remove one of three lines | 282,240 | 0 | 282,240 | 0 | 0 |
| Rewrite all lines | 282,240 | 0 | 0 | 282,240 | 0 |
| Shared boilerplate and one unique line | 282,240 | 0 | 0 | 282,240 | 0 |
| Send a line to another section | 282,240 | 0 | 0 | 282,240 | 0 |
| Reverse the first two lines | 282,240 | 0 | 0 | 282,240 | 0 |
| Supporting lines move, topic sentence stays | 0 | 0 | 0 | 0 | 0 |
| Supporting lines move, topic sentence gets rewritten in place | 0 | 0 | 0 | 0 | 282,240 |

The default produced zero false mappings in every condition. Its misses equal expected moves minus default correct in each row. See [the recorded counts and file digests](edited-moves.json). The settings produced the same outcomes on unchanged bodies and explicit markers. The optional rule recovered 846,720 moves across the insertion, deletion and replacement conditions.

## A counterexample matters more than an average

Imagine two teams exchange workspaces. The first two lines in each section say which workspace and profile to open. The last line names the task. If the last line stays put, it conflicts with the moving lines and the rule abstains. If the writer also edits that line, the conflict disappears. Following the workspace then recommends the wrong task for every displaced pair. These invented frequencies cannot predict precision in a real repository.

Use this signal for review. Prefer a stable explicit name when the topic matters more than the surrounding wording. A fully rewritten section needs another source of evidence.

## Repeat

Use the [tested checker revision](https://github.com/DioExodus99/codex-oss-starter/commit/d9b06d4ffe00a8bf47965a9973885731d3e9e93d) with the linked experiment. A four-topic run is a quick check. The full run used Python 3.12.

~~~sh
python research/edited_moves.py --size 4
python research/edited_moves.py --size 8 --jobs 4 > /tmp/edited-moves.json
diff research/edited-moves.json /tmp/edited-moves.json
~~~
