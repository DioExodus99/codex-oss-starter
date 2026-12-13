# Rechecking the final code

The long studies span several versions of the checker. To see whether later changes affected earlier findings, we reran the following studies on the same three application files from [the frozen revision](https://github.com/DioExodus99/codex-oss-starter/tree/74b062b901ac2979c3193ac39245bd25e9c123f3). The individual study pages retain their original results.

| Test | Scope of replay | Result |
| --- | --- | --- |
| [Folder review](review-final.json) | 446,400 folder pairs, Python 3.12 | All six score rows matched the [original](review-results.json) |
| [Link repairs](repair-final.json) | 348,480 folder pairs, Python 3.12 | All twelve rows matched the [revised rule](repair-after.json) |
| [Anchor collisions](collision-replay.json) | 104,976 documents, Python 3.13 | Same classification counts as the [earlier scan](collision-after.json) |
| [Section order](order-replay.json) | Two through eight sections, Python 3.13 | Every recorded value matched the [earlier sweep](order-results.json) at those sizes |
| [Stable names](identity-replay.json) | Two through eight sections, Python 3.13 | Every recorded value matched the [earlier sweep](identity-results.json) at those sizes |

The two section replays each covered 46,232 orders in six conditions. The longer runs through ten sections are historical measurements. The folder comparisons still have their documented blind spots, including edits that hide an unmarked section move and repeated labels that make repairs ambiguous.

## Check the interpreter version

We repeated the complete 446,400-pair folder matrix, the 104,976-document collision matrix and both permutation replays through size eight with the same frozen files under CPython 3.12.16 and 3.13.5 on Linux. Each of those four JSON files was byte-identical across the two interpreters. The 348,480-pair link repair experiment here ran on 3.12 only. Windows and macOS were not tested.

## Run the replays

Use a full clone. Copy the historical application files and test generators to a new temporary folder. The smaller verification command at the end of this page needs only the checked-in JSON and tests.

~~~sh
work=$(mktemp -d)
mkdir "$work/research"
rev=74b062b901ac2979c3193ac39245bd25e9c123f3
for file in check_links.py compare_sections.py review_docs.py research/review_matrix.py research/repair_test.py research/collision_test.py research/order_test.py research/identity_test.py
do
  git show "$rev:$file" > "$work/$file"
done
~~~

With Python 3.12, run the two directory studies.

~~~sh
python "$work/research/review_matrix.py" "$work/review.json" --size 5 --jobs 4
python "$work/research/repair_test.py" "$work/repair.json" --size 5 --jobs 4
diff research/review-final.json "$work/review.json"
diff research/repair-final.json "$work/repair.json"
~~~

With Python 3.13, run the collision and permutation replays. These programs have no external dependencies.

~~~sh
python "$work/research/collision_test.py" "$work/collision.json" --size 4 --jobs 3
python "$work/research/order_test.py" "$work/order.json" --maximum 8 --jobs 2
python "$work/research/identity_test.py" "$work/identity.json" --maximum 8 --jobs 2
for study in collision order identity
do
  diff "research/$study-replay.json" "$work/$study.json"
done
~~~

To compare interpreters directly, rerun the three commands above with Python 3.12 and the directory review with Python 3.13. Compare against the same files. The interpreter version is external to the JSON reports.

For quick consistency checks only, use `python -m unittest test_results -v` from the repository root. An independent sequential run of [the renderer comparison](RENDERERS.md#full-grid-using-the-lua-api) also reproduced the complete four-part JSON byte for byte. That study used the older parser identified on its page.

## Exercise this repository's own links

Run `python research/removal_test.py` from a clean checkout. The [removal test](removal_test.py) makes a disposable copy of the linked Markdown and uses empty placeholders for other files. It moves one target at a time out of the temporary tree, checks every referring file, line and link against the initial inventory, and restores the target. The original checkout stays untouched.

On [the snapshot before adding this test](https://github.com/DioExodus99/codex-oss-starter/tree/4f1badd3c4b88659935f5234585da48125617d42), 16 documents referenced 107 different local files other than themselves. Removing those targets one at a time produced the expected 155 missing-link warnings, with none left after restoration. The counts will change as documentation grows. The inventory and reviewer share a link parser, so this checks reporting on known links and cannot reveal links the parser failed to extract in the first place.
