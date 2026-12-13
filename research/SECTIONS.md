# Can a link break without a file moving?

Yes. A reader can reach the right document and still miss the section. We used [the Question Tree README at a pinned revision](https://github.com/DioExodus99/the-question-tree/blob/5f8a67c8894cf5900981a07586a66b0e6ea3da57/README.md) as a small source of real section links. We restricted this experiment to references into two Markdown documents. No source documents were changed.

[Five links](section-probe.json) pointed to headings the checker could resolve, four in the thesis and one in the question log. For each one we appended a word to that heading in a separate in-memory copy, leaving every filename and link unchanged. All five original fragments went missing after the individual edits. These examples test simple heading renames. They do not measure the checker's performance on unrelated projects or establish what a live website renders.

To repeat with Python 3.10 or later, start at the project root. The download step is separate from the [offline check](section_probe.py).

~~~sh
work=$(mktemp -d)
rev=5f8a67c8894cf5900981a07586a66b0e6ea3da57
for file in README.md THESIS.md QUESTION_LOG.md
do
  curl -fsSL "https://raw.githubusercontent.com/DioExodus99/the-question-tree/$rev/$file" -o "$work/$file"
done
python research/section_probe.py "$work" > "$work/output.json"
diff research/section-probe.json "$work/output.json"
~~~

Only three files are needed for this experiment. A full file-existence scan of the partial download would flag other assets that were deliberately omitted.

## What happens when two anchors share a name?

A heading can produce the same fragment as a custom marker. A set of names loses this distinction. The checker now counts recognized locations and reports an ambiguous destination at the link that uses it. Identical `id` and `name` attributes on one tag count as one location. Two tags with the same name count as two.

[The collision experiment](collision_test.py) constructs a guide from 18 block types and a second page with six links. Each block has a declared list of explicit locations and a flag indicating whether it introduces a heading. The expected inventory numbers repeated headings independently and adds each explicit location, ignoring code examples and comments. It tries a case variant, a percent-encoded equivalent, a second topic and two suffixed headings among the six links. A document is exact only if every link gets its correct classification.

These are constructed expectations for the project's rule. They cannot establish how a hosting service sanitizes HTML or how a browser chooses between duplicate locations. Test a small grid from the repository root with Python 3.12.

~~~sh
python research/collision_test.py collisions.json --size 2
~~~

At size four the test uses all 18⁴ ordered block combinations with repetition.

## Collision results

The [old scanner](collision-before.json) and [revised scanner](collision-after.json) each reviewed 104,976 generated guides with 629,856 link uses. The exact guide count increased from 21,448 to 104,976.

| Expected class | Uses | Correct before | Correct after |
| --- | ---: | ---: | ---: |
| One location | 137,728 | 137,728 | 137,728 |
| No location | 316,957 | 316,957 | 316,957 |
| Multiple locations | 175,171 | 0 | 175,171 |

The previous checker had only two possible classifications and accepted every ambiguous link. The new rule distinguishes multiple locations without changing the classifications for zero or one in this grid. The deliberate reuse of the same few names makes collisions common. Do not use this share to estimate their prevalence in actual repositories.

~~~sh
work=$(mktemp -d)
mkdir "$work/research"
cp research/collision_test.py "$work/research/"
git show 7e7ca093c61e0e68b44dbd9a3a7124adcb70d4b5:check_links.py > "$work/check_links.py"
python "$work/research/collision_test.py" "$work/before.json" --size 4
diff research/collision-before.json "$work/before.json"
git show 6d7f9ab19b8be1120e586fa69438fdc01584edd8:check_links.py > "$work/check_links.py"
python "$work/research/collision_test.py" "$work/after.json" --size 4
diff research/collision-after.json "$work/after.json"
~~~
