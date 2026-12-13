# Do corrected links still cause alerts?

Two setup sections switch places. The maintainer repairs both links.

~~~md
[Server](guide.md#setup)
[Client](guide.md#setup-1)
~~~

~~~md
[Server](guide.md#setup-1)
[Client](guide.md#setup)
~~~

The old and new lists both contain the same two destinations. A reviewer that matches only by source file and destination flags **both repaired links**. Reversing the source lines also shows why comparing line numbers is unreliable. The [section permutation study](ORDER.md) established which anchors changed meaning. This follow-up asks which links actually need attention.

## Design

[The repair test](repair_test.py) builds two local folders for each review. It assigns each link a subject independently of the generated anchor. Each subject has three states, absent, using its old address, or updated to follow its instructions. We skip the all-absent case. Updating a link to a section that stayed in place has no visible effect. Each subject is scored against its final destination.

We vary four forms and three source layouts.

- Inline Markdown, HTML links and reference-style links target unchanged text under repeated headings.
- The fourth form uses inline links to repeated headings whose instructions are edited and have explicit section names. A correct alert must suggest the permanent name.
- Layouts use distinct labels, identical labels, or distinct labels in reversed source order. Reference links always have a distinct reference key, even with identical visible labels.

The experiment counts a suggestion as correct only when both the source line and suggested anchor match. A false alert can coincide with a miss if a suggestion points to the wrong place. A clean review with an alert is a review containing zero stale links but at least one warning. Temporary files contain no real user content.

At size three the [pilot](repair-pilot.json) produced 108 correct warnings and 72 false alerts in each of the 12 conditions. In each condition 17 of 156 reviews alerted even though all links led to their intended topic. This provides a concrete test for a change to the matching rule.

## Replay

Run from a full checkout on Python 3.12. The test uses the standard library and accepts sizes two through five. For five topics there are 120 orders and 242 nonempty link configurations per condition.

~~~sh
work=$(mktemp -d)
mkdir "$work/research"
cp research/repair_test.py "$work/research/"
rev=1a9c8afc0bacdd59995d2fd3c2bbd75424ddb0e5
for file in check_links.py compare_sections.py review_docs.py
do
  git show "$rev:$file" > "$work/$file"
done
python "$work/research/repair_test.py" "$work/pilot.json" --size 3
diff research/repair-pilot.json "$work/pilot.json"
~~~

## After matching source lines

[The revised pilot](repair-pilot-after.json) uses the same input generator. For every source and destination file pair, ignore the literal link destination if it occurs once on its line. Preserve the entire use line for a reference whose definition is elsewhere. Suppress a warning only when a unique matching line was pointed at the old section and its new link follows the observed move. If two candidate links share one line the reviewer leaves them for manual review.

| Across 1,872 reviews per version | Correct suggestions | False alerts | Missed stale links | Clean reviews with an alert |
| --- | ---: | ---: | ---: | ---: |
| File and destination | 1,296 | 864 | 0 | 204 |
| Unique line evidence added | 1,296 | 216 | 0 | 51 |

All remaining false alerts came from repeated generic lines without individual reference keys. The reference condition with identical visible labels still provided a unique source key for each topic. Use descriptive labels for readers and keep each link on its own line when practical. A matching line is evidence of continuity. Reusing the same prose for a new purpose can fool the reviewer.

~~~sh
rev=7e7ca093c61e0e68b44dbd9a3a7124adcb70d4b5
for file in check_links.py compare_sections.py review_docs.py
do
  git show "$rev:$file" > "$work/$file"
done
python "$work/research/repair_test.py" "$work/after.json" --size 3
diff research/repair-pilot-after.json "$work/after.json"
~~~
