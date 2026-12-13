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

## Five-topic results

We evaluated 348,480 folder pairs per revision. There were 120 topic orders, 242 nonempty link configurations and 12 presentation conditions. The [original](repair-before.json) and [revised](repair-after.json) versions used the same generator, link parser and section comparison code. Only the folder reviewer differed.

| Reviewer | Correct suggestions | False alerts | Missed stale links | Clean reviews with an alert |
| --- | ---: | ---: | ---: | ---: |
| Original | 466,560 | 311,040 | 0 | 36,228 |
| With line matching | 466,560 | 77,760 | 0 | 9,057 |

The new rule removed 233,280 false alerts in this grid. Each of the 12 conditions originally contributed 25,920 false alerts. Nine conditions lost all of them. Three with indistinguishable lines retained all of them. **The 75% reduction depends directly on this mixture of templates.** It does not predict the reduction on any given project.

Every review here has valid file and fragment targets. The test also assumes that the subject of a link persists through the change. It cannot measure what happens when an author intentionally reuses a label to introduce a different subject. For an indistinguishable pair, review the links in their surrounding paragraphs.

~~~sh
for version in before after
do
  rev=1a9c8afc0bacdd59995d2fd3c2bbd75424ddb0e5
  if [ "$version" = after ]; then rev=7e7ca093c61e0e68b44dbd9a3a7124adcb70d4b5; fi
  for file in check_links.py compare_sections.py review_docs.py
  do
    git show "$rev:$file" > "$work/$file"
  done
  python "$work/research/repair_test.py" "$work/$version.json" --size 5 --jobs 2
  diff "research/repair-$version.json" "$work/$version.json"
done
~~~

## Replay on the frozen checker

After adding collision checks and the quoted-definition fix, we repeated the five-topic study with [the frozen code](repair-final.json). All twelve conditions retained their previous counts. The same 77,760 ambiguous alerts remain, and all 466,560 stale links still received the intended suggestion.

~~~sh
rev=74b062b901ac2979c3193ac39245bd25e9c123f3
for file in check_links.py compare_sections.py review_docs.py
do
  git show "$rev:$file" > "$work/$file"
done
python "$work/research/repair_test.py" "$work/final.json" --size 5 --jobs 4
diff research/repair-final.json "$work/final.json"
~~~
