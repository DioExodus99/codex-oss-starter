# When only the dark image is missing

A README can work for readers in light mode while a different file is missing for readers in dark mode. This example contains two image paths.

~~~html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="night.svg">
  <img src="day.svg" alt="Architecture diagram">
</picture>
~~~

A local file check needs both paths even if the current screen would display only one. The checker now inspects `src` and `srcset` on `source` and `img`. It extracts candidate URLs using the token boundaries in the [HTML Standard](https://html.spec.whatwg.org/multipage/images.html#parse-a-srcset-attribute). A comma can be part of a filename or a data URL. Splitting at every comma would invent extra destinations. The scanner checks local paths, skips remote and data URLs, and reports the opening tag's line. It does not validate descriptors or emulate browser image selection.

## Two different tests

[POps issue 76](https://github.com/PashaCore/POps/issues/76) describes an actual need for picture checks. We copied the five picture blocks from [one public README](https://github.com/PashaCore/POps/blob/be3812512746926f5a5157172eb9812e6ec6f886/README.md) into a temporary file and created ten empty local placeholders at independently specified paths. Each test removed and restored exactly one placeholder. The expected result was one missing path matching the file removed. Both versions reported a clean folder before and after the removals.

The synthetic test varies tag, first and second URL, density or width descriptor, whitespace and surrounding context. Inline and block examples should yield two candidate URLs in order, even if the URLs are identical. Fenced code and HTML comments should yield none. Remote and data URLs count in this extraction test because skipping those destinations happens later during the local file check.

| Measurement | [Before](picture-before.json) | [After](picture-after.json) |
| --- | ---: | ---: |
| Simulated file removals detected | 5 of 10 | 10 of 10 |
| Unrelated missing path reports | 0 | 0 |
| Synthetic cases with incorrect extractions | 900 of 1,800 | 0 of 1,800 |

The missing files were deliberately simulated. The result makes no claim about missing assets in POps itself, acceptance of this tool by that project, or support for arbitrary HTML.

## Reproduce

[The script](picture_test.py) runs offline. Omit `--readme` for the synthetic cases alone. For the paired run, obtain the exact linked README separately and set the shell variable `README_FILE` to its local path. The script checks the input digest before extracting the picture blocks.

~~~sh
tmp=$(mktemp -d)
mkdir "$tmp/research"
cp research/picture_test.py "$tmp/research/"
git show f9e571ccaeb856d17f264514891faa81d3f917f5:check_links.py > "$tmp/check_links.py"
python "$tmp/research/picture_test.py" --readme "$README_FILE" > "$tmp/before.json"
python research/picture_test.py --readme "$README_FILE" > "$tmp/after.json"
diff research/picture-before.json "$tmp/before.json"
diff research/picture-after.json "$tmp/after.json"
~~~
