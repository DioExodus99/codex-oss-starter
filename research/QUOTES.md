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
cp check_links.py "$work/check_links.py"
python "$work/research/quote_test.py" "$work/previous.py" "$work/result.json"
diff research/quote-results.json "$work/result.json"
~~~
