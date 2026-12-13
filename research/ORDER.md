# When an anchor survives but changes its destination

A reader bookmarks a link to the first setup section of this document.

~~~md
## Setup

Start the server.

## Setup

Prepare the client.
~~~

Swap the sections. The set of anchor names is unchanged. A check for missing anchors still succeeds, yet the old first anchor now leads to the client instructions.

[Compare two versions](../compare_sections.py) to identify these candidates for review. For sections without a stable marker, the original comparison rule applies. For each generated heading the tool extracts the body up to the next heading at any level, strips empty lines from the ends and compares the pair of normalized title and body. It skips a match if the body changed, is empty or occurs multiple times under the same normalized title. It also skips a move when the old anchor disappeared, which is a different kind of defect. Output includes only anchor names and line numbers. Distinct, descriptive headings prevent the ambiguity in this example.

## Study design

[The permutation test](order_test.py) assigns each section an identity and generates every permutation from size two up to a chosen maximum. It derives the expected old-to-new anchor mappings from those identities before looking at the tool's predictions. Every ordering is tested under six conditions.

| Condition | What varies |
| --- | --- |
| same | Equal headings, distinct unchanged bodies |
| styled | Different capitalization and punctuation that normalize to the same slug |
| unique | Every section has a distinct heading that travels with it |
| first_edit | The first original body changes in the new document |
| all_edited | Every body changes |
| indistinguishable | All bodies and headings are identical |

A **move** means a section identity changes its generated anchor while the old anchor remains. **Detected** requires predicting the exact old and new anchors. An extra mapping is a false alert. A missing expected mapping is a miss. Identical bodies provide a negative control for identifiability. Their hidden identities can change position without any visible change to the document. They measure the limit of the test, not an observable reader error.

For equal headings at size n, every position is fixed in (n−1)! orderings. Summing over positions gives one fixed position on average, hence n−1 moves per ordering on average. The generator checks this combinatorial identity independently at each size. For distinct headings, all anchor names travel with their section so the expected move count is zero.

## Run locally

Use Python 3.10+ with no third-party dependencies. From the repository root, run this small version first.

~~~sh
python research/order_test.py order-results.json --maximum 6
~~~

Use `--maximum 10` for the long run. The program writes cumulative results after each completed size. These synthetic permutations share a small set of assumptions. Accuracy on the unchanged bodies cannot be generalized to arbitrary edits, nested content or a specific hosting service.

## Does the warning reach the right source file?

[The directory test](review_matrix.py) writes disposable before and after projects locally and calls the public review function. It checks all 120 orders of five sections, all 31 nonempty subsets of their anchors, four destination syntaxes, five path spellings and six edits. A full run covers 446,400 reviews. Each version uses a different line for the pre-existing problem. The review should count it only once across versions unless a second copy appears.

| Edit | Expected review behavior |
| --- | --- |
| Keep bodies | Suggest a new anchor only when a linked identity moved |
| Edit all bodies | Withhold suggestions even when identities moved |
| Rename all headings | Report the missing anchors |
| Add a copy of an old issue | Report one new issue plus qualifying moves |
| Remove the target document | Report a missing file per link |
| Repair the old issue | Count a cleared finding plus qualifying moves |

The four forms are inline links, HTML anchors, references and image notation. An image pointing to a Markdown file is a deliberate synthetic edge case. The five path spellings include a subdirectory, an encoded space and an absolute path rooted at the scanned folder. Expected locations come from permuting section identities. A policy pass includes withholding uncertain results, so it cannot be used as a measure of sensitivity to edits.

~~~sh
python research/review_matrix.py review-results.json --size 2
~~~

The small run uses two movable sections and three fixed ones. For the full grid pass `--size 5`. All temporary projects are removed automatically.

## Completed permutation sweep

[Counts by size and condition](order-results.json). We enumerated 4,037,912 orderings across sizes 2 through 10 and exercised each order in six conditions, for 24,227,472 version comparisons. The generated anchor **set** stayed identical in every comparison. Comparing anchor sets alone therefore cannot detect the section moves in this design.

| Condition | Moved identities | Exact suggestions | Missed moves |
| --- | ---: | ---: | ---: |
| Same title | 35,878,886 | 35,878,886 | 0 |
| Different style, same slug | 35,878,886 | 35,878,886 | 0 |
| Distinct titles | 0 | 0 | 0 |
| First body edited | 35,878,886 | 32,250,087 | 3,628,799 |
| Every body edited | 35,878,886 | 0 | 35,878,886 |
| Indistinguishable bodies | 35,878,886 | 0 | 35,878,886 |

The tool made zero false suggestions in this particular grid. That is a consequence of the limited edit model. An author who swaps the text while keeping each section's intended role unchanged can create misleading matches. The tool identifies moved text, not an author's intention.

For size ten alone, each repeated-title condition produced 32,659,200 moves across 3,628,800 permutations, or nine per permutation on average. Real authors rarely shuffle whole guides uniformly. The result is a stress test of the matching rule, not an estimate of how often links break in practice.

Reproduce with Python 3.12 at commit `59485707`. The saved SHA-256 hashes identify the checker and comparison module.

~~~sh
work=$(mktemp -d)
mkdir -p "$work/research"
rev=5948570717604780c4302b9ad5bc946aa7b20fa1
for file in check_links.py compare_sections.py research/order_test.py
do
  git show "$rev:$file" > "$work/$file"
done
python "$work/research/order_test.py" "$work/order.json" --maximum 10 --jobs 4
diff research/order-results.json "$work/order.json"
~~~

## Completed directory review

[Directory results](review-results.json) cover 74,400 reviews for each of the six edits. The reviewer matched the specified policy in all 446,400 comparisons. Renaming headings introduced 192,000 missing anchors. Removing the guide introduced 192,000 missing files counted per link. Duplicating an existing problem added 74,400 warnings. The three conditions that preserved bodies and headings each produced 153,600 correct suggestions.

That success hides a limitation. In the condition where all instructions changed, **153,600 linked moves went undetected**. The policy explicitly allowed the reviewer to abstain. A clean result cannot establish that every link retained its meaning.

To reproduce the run, use a full clone and Python 3.12. The test program lives alongside these results and the reviewed code comes from the earlier snapshot.

~~~sh
work=$(mktemp -d)
mkdir "$work/research"
cp research/review_matrix.py "$work/research/"
rev=bb43d69b40f9ca5a588204ddadd5d73ada47463f
for file in check_links.py compare_sections.py review_docs.py
do
  git show "$rev:$file" > "$work/$file"
done
python "$work/research/review_matrix.py" "$work/reviews.json" --size 5 --jobs 2
diff research/review-results.json "$work/reviews.json"
~~~

## Can a permanent name preserve the destination?

[The identity experiment](identity_test.py) edits every body and varies what happens to the section name. The expected subject follows its instructions. A correct suggestion must identify the old generated anchor, its new position and the subject's correct permanent name together.

| Label condition | Change |
| --- | --- |
| absent | No section has a marker |
| stable | Each unique name stays with its subject |
| duplicate | Every section uses the same name |
| position | Each name stays at its original page position |
| switched | Swap the names of subjects zero and one regardless of order |
| deleted | Remove the name of subject zero |

Switching two names deliberately separates a reader's intended subject from the identifier the program sees. A wrong suggested destination counts as a false suggestion and can also leave a real move undetected. We count the number of affected documents separately.

~~~sh
python research/identity_test.py names.json --maximum 6
~~~

## Replay after recognizing repairs

[The 446,400-review replay](review-replay.json) reproduced every count and all policy decisions after the change to [recognize repaired links](REPAIRS.md). The original folder matrix does not include coordinated link fixes, so the separate repair study is essential to observe that improvement.

~~~sh
work=$(mktemp -d)
mkdir "$work/research"
rev=7e7ca093c61e0e68b44dbd9a3a7124adcb70d4b5
for file in check_links.py compare_sections.py review_docs.py research/review_matrix.py
do
  git show "$rev:$file" > "$work/$file"
done
python "$work/research/review_matrix.py" "$work/replay.json" --size 5
diff research/review-replay.json "$work/replay.json"
~~~

## Completed identity sweep

[Results for named sections](identity-results.json) cover 4,037,912 orders tested six ways, giving 24,227,472 comparisons. Each condition contains 35,878,886 moves. Every instruction changed.

| Section names | Correct suggestions | False suggestions | Missed moves |
| --- | ---: | ---: | ---: |
| None | 0 | 0 | 35,878,886 |
| Unique and carried with each subject | 35,878,886 | 0 | 0 |
| Same name everywhere | 0 | 0 | 35,878,886 |
| Fixed to position | 0 | 0 | 35,878,886 |
| Two names exchanged | 28,621,288 | 7,257,598 | 7,257,598 |
| First name deleted | 32,250,087 | 0 | 3,628,799 |

Exchanging two valid names generated a false suggestion in 3,991,678 of the 4,037,912 orders. Deleting one name instead left the other subjects identifiable. If you move a section, move its name with it. If you change its purpose, review existing links before reusing the name. A linter cannot recover the intended topic from a unique but incorrect identifier.

The experiment used the initial named-section implementation. Later changes also consider collisions with inline markers elsewhere in the file. To reproduce the historical run, use Python 3.12 and the first commit containing the study.

~~~sh
work=$(mktemp -d)
mkdir "$work/research"
rev=5dabae3986b32b8be635b4063017ef2647a42cc3
for file in check_links.py compare_sections.py research/identity_test.py
do
  git show "$rev:$file" > "$work/$file"
done
python "$work/research/identity_test.py" "$work/identity.json" --maximum 10 --jobs 4
diff research/identity-results.json "$work/identity.json"
~~~
