# When every link in the project is fixed

Send a client a link to the second Setup heading. Later, an editor puts the client instructions first and repairs the table of contents. The old message still sends the client to the server section. The two addresses work, and an ordinary review of the updated table of contents is clean.

[Try this case with a saved list](../README.md#check-readers-saved-bookmarks). The reviewer can only check addresses you supply. It never needs access to your inbox or browser.

## A controlled test

We generated six numbered topics, all called Setup, and all 720 possible orders. In every order the table of contents links to the right six topics. We ran one review of the project and one with six additional addresses saved from the original guide. The list stayed fixed throughout each condition.

The table counts individual bookmarks across orders. Each row has 4,320 observations. A bookmark is stale if the synthetic topic ID at its destination changed. For a suggestion to count as correct it must identify both the right list line and the expected destination.

| Instructions and saved address | Stale | Correct suggestions | Missed | Extra |
| --- | ---: | ---: | ---: | ---: |
| Distinct unchanged instructions, generated address | 3,600 | 3,600 | 0 | 0 |
| Rewritten instructions, generated address | 3,600 | 0 | 3,600 | 0 |
| Identical instructions, generated address | 3,600 | 0 | 3,600 | 0 |
| Rewritten instructions with a permanent marker, generated address | 3,600 | 3,600 | 0 | 0 |
| Rewritten instructions with a permanent marker, marker address | 0 | 0 | 0 | 0 |

All project-only reviews were clean. The number 3,600 follows from each topic staying in its original position in 120 of 720 orders. Across six topics, that leaves 6 × 600 displaced addresses. In the identical-text control only the generator knows the identities. There is no visible distinction for a reader or the checker to recover.

**The address you share matters.** Keeping a unique marker next to its instructions helped the reviewer suggest a repair for an old generated address. Sharing the marker address in the first place kept it working throughout this experiment. Check that your publishing system retains the marker. A reader's saved link cannot be rewritten by this tool.

This study measures default matching on invented data with distinct source labels. It does not measure how often the problem occurs, what readers actually save or whether a given site preserves HTML anchors.

## Reproduce

Use [the reviewer revision](https://github.com/DioExodus99/codex-oss-starter/tree/51f078a75c239af474a7e676ea7197b11185360d) and the [experiment](bookmark_test.py). Run these commands in Bash from a clone with that history. The script creates disposable directories and works without network access.

~~~sh
set -eu
work=$(mktemp -d)
mkdir "$work/research"
cp research/bookmark_test.py "$work/research/"
for src in review_docs.py check_links.py compare_sections.py
do
  git show "51f078a75c239af474a7e676ea7197b11185360d:$src" > "$work/$src"
done
python3 "$work/research/bookmark_test.py" --size 6 > "$work/results.json"
diff research/bookmark-results.json "$work/results.json"
~~~

The [recorded results](bookmark-results.json) include SHA-256 digests. Use `--size 3` for a quick check with six orders.
