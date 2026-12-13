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
