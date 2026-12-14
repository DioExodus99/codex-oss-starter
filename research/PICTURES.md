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

[The script](picture_test.py) runs offline. Omit `--readme` for the synthetic cases alone. For the paired run, obtain the exact linked README separately and set the shell variable `README_FILE` to its local path. The script checks the input digest before extracting the picture blocks. Each result includes a digest of the checker, so both comparisons below use the original checker revisions.

~~~sh
tmp=$(mktemp -d)
mkdir "$tmp/research"
cp research/picture_test.py "$tmp/research/"
git show f9e571ccaeb856d17f264514891faa81d3f917f5:check_links.py > "$tmp/check_links.py"
python "$tmp/research/picture_test.py" --readme "$README_FILE" > "$tmp/before.json"
git show fefe8a7f21ff347076d35dea3f2d32720dfe7c43:check_links.py > "$tmp/check_links.py"
python "$tmp/research/picture_test.py" --readme "$README_FILE" > "$tmp/after.json"
diff research/picture-before.json "$tmp/before.json"
diff research/picture-after.json "$tmp/after.json"
~~~

## Replay on 22 project READMEs

The [earlier README comparison](READMES.md) collected paths from rendered HTML using anchors, image `src` values and embedded resources. When we reran that measurement with the updated checker, agreement dropped from 22 documents to 21. Both renderers produced HTML containing a [local dark-mode logo in Mistune](https://github.com/lepture/mistune/blob/f7ec702edfc1ad5579a76f881238841af266d93c/README.md#L4). The old measurement omitted that `srcset` attribute. The new checker included it.

[The follow-up script](picture_replay.py) preserves the old measurement and computes a second one. It independently accepts only simple one-URL candidate attributes. It stops on multi-candidate lists instead of using the checker's own tokenizer to grade it. The input selection and file digests are unchanged. Both renderers returned four picture candidates, one local and three external.

| Reference inventory | Markdown-it-py | Pandoc |
| --- | ---: | ---: |
| Original local paths | 79 | 79 |
| Exact documents with the original inventory | 21 of 22 | 21 of 22 |
| Local paths including single image candidates | 80 | 80 |
| Exact documents with the extended inventory | 22 of 22 | 22 of 22 |

[Recorded output](picture-replay.json) includes the per-project counts for all three documents with picture candidates. This is a follow-up designed after seeing the mismatch. It verifies path extraction in this collection. It does not check whether those files are present and it cannot validate lists of several candidates.

To repeat, follow the [README input preparation](READMES.md#reproduce) and run the following from the project root in the same shell with Python 3.13, markdown-it-py 3.0.0 and Pandoc 3.1.11.1.

~~~sh
cp research/*.py research/readmes.json "$work/research/"
git show fefe8a7f21ff347076d35dea3f2d32720dfe7c43:check_links.py > "$work/check_links.py"
python3 "$work/research/picture_replay.py" "$work/docs" > "$work/picture-replay.json"
diff research/picture-replay.json "$work/picture-replay.json"
~~~
