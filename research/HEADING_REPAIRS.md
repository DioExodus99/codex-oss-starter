# When every link says Read

A page has a Server heading and a Client heading. Under each, a link says Read. A maintainer swaps two sections of the destination guide, fixes both addresses and reverses the order of the source headings. The link labels and line numbers cannot tell us which Read link belongs to the server.

The reviewer now uses the nearest preceding heading as a fallback when several source lines have the same text after removing their destinations. It requires the same parsed title in both versions, a unique normalized heading in each source, and a single matching line under that heading. It only suppresses a warning when the updated address agrees with the section move. No headings are needed for lines that were already unique.

## Controlled comparison

[The script](heading_repairs.py) enumerates all 24 orderings of four topics. Each topic has three link states, absent, unchanged or repaired. We skip the all-absent state, leaving 80 choices per ordering. The script assigns the intended topic before constructing either document. A correct alert needs both the right source line and the right suggested anchor.

Each row covers 1,920 comparisons and 1,944 stale links. Both versions identified every stale link in every row. The table counts **extra warnings on repaired links**.

| Source layout | Before | After |
| --- | ---: | ---: |
| Unique headings | 1,296 | 0 |
| Unique headings in reverse order | 1,296 | 0 |
| Underlined headings | 1,296 | 0 |
| HTML links under unique headings | 1,296 | 0 |
| No headings | 1,296 | 1,296 |
| Identical headings | 1,296 | 1,296 |
| Renamed headings | 1,296 | 1,296 |
| Total | 9,072 | 3,888 |

Across 13,440 comparisons, the number of completely repaired or otherwise clean reviews that still triggered a warning fell from 1,575 to 675. See the [baseline](heading-before.json) and [revised results](heading-after.json).

The ambiguous cases are intentional controls. Silent suppression would require assuming which link the author meant. Even a distinct heading can mislead if the writer changes its meaning but keeps the title. This experiment only models fixed topic identities and single links on separate lines. It gives no estimate of the prevalence of these layouts in real repositories.

## Repeat the paired run

Use a Git checkout containing this experiment and the baseline commit. Keep the data files separate from the temporary checkout. Python 3.12 was used for the recorded runs.

~~~sh
tmp=$(mktemp -d)
mkdir "$tmp/research"
cp research/heading_repairs.py "$tmp/research/"
for file in check_links.py compare_sections.py review_docs.py
do
  git show "d9b06d4ffe00a8bf47965a9973885731d3e9e93d:$file" > "$tmp/$file"
done
python "$tmp/research/heading_repairs.py" --size 4 --jobs 2 > "$tmp/before.json"
python research/heading_repairs.py --size 4 --jobs 2 > "$tmp/after.json"
diff research/heading-before.json "$tmp/before.json"
diff research/heading-after.json "$tmp/after.json"
~~~

The JSON includes code digests. If a later revision changes the digests, compare the scores separately.

## Did older cases regress?

We reran the original [five-topic repair experiment](REPAIRS.md) twice with the default settings. That experiment does not provide distinct headings for the repeated labels. Its purpose here is to check compatibility.

| Version | Reviews | Stale links detected | Missed | False warnings | Clean reviews with alerts |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Historical result](repair-final.json) | 348,480 | 466,560 | 0 | 77,760 | 9,057 |
| [Opt-in edits available, disabled](repair-edit-default.json) | 348,480 | 466,560 | 0 | 77,760 | 9,057 |
| [Heading fallback enabled](repair-heading-default.json) | 348,480 | 466,560 | 0 | 77,760 | 9,057 |

All twelve score rows matched exactly. These are replays of the same inputs, so the trials do not provide three independent estimates of accuracy. The old false warnings persist when no distinct heading identifies the link.

From either revision below, run the same program with the corresponding output path. The checksum fields identify the source files for each replay.

~~~sh
# d9b06d4ffe00a8bf47965a9973885731d3e9e93d
python research/repair_test.py /tmp/repair-edit-default.json --size 5 --jobs 4
# 03db0278a254f79b254c370254c129747f2705d4
python research/repair_test.py /tmp/repair-heading-default.json --size 5 --jobs 5
~~~
