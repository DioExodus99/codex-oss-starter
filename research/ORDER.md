# When an anchor survives but changes its destination

A reader bookmarks a link to the first setup section of this document.

~~~md
## Setup

Start the server.

## Setup

Prepare the client.
~~~

Swap the sections. The set of anchor names is unchanged. A check for missing anchors still succeeds, yet the old first anchor now leads to the client instructions.

[Compare two versions](../compare_sections.py) to identify these candidates for review. For each generated heading the tool extracts the body up to the next heading at any level, strips empty lines from the ends and compares the pair of normalized title and body. It skips a match if the body changed, is empty or occurs multiple times under the same normalized title. It also skips a move when the old anchor disappeared, which is a different kind of defect. Output includes only anchor names and line numbers. Distinct, descriptive headings prevent the ambiguity in this example.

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
