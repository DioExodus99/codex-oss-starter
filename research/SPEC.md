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
