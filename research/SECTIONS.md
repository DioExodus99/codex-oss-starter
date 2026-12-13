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
