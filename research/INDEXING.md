# How much work does a one-page edit need?

In a synthetic project with 10,000 linked guides, moving a section in one guide used to trigger 20,000 calls to build section comparison indexes. The revised reviewer built two, one for each version of the edited guide. Both runs suggested the same repair.

| Guides with sections swapped | Earlier builds | Revised builds | Possible moves in each report |
| ---: | ---: | ---: | ---: |
| 0 | 20,000 | 0 | 0 |
| 1 | 20,000 | 2 | 1 |
| 10,000 | 20,000 | 20,000 | 10,000 |

Each guide starts with a server section and a client section named Setup, followed by ten additional headings. An index page links to the first Setup in each guide. Swapping the instructions leaves a valid link to the wrong section. Every expected warning suggested `setup-1`. We ran each row with exact matching and again with edited-section matching enabled. The SHA-256 digests of the full sorted JSON reports matched in all six comparisons.

The change skips section comparison for equal document text. Both trees still undergo ordinary file and anchor checks. Reading the two versions still costs time. Call counts measure one part of review, so they do not predict overall speed or memory use. These fixtures have a single source page and simple target pages. They offer no estimate of accuracy on other projects.

## Reproduce the count

Run from a clone with both commits available. This Bash example extracts three modules into temporary folders, leaving your checkout alone. Use Python 3.10+ with assertions enabled. Start with `--pages 20` for a quick run. The full run creates over 20,000 files per scenario.

~~~sh
set -eu
out=$(mktemp -d)
echo "$out"
for rev in db6468945248341375d3f872361d91b361b89a8c f9e571ccaeb856d17f264514891faa81d3f917f5
do
  mkdir -p "$out/$rev/research"
  cp research/unchanged_review.py "$out/$rev/research/"
  for src in check_links.py compare_sections.py review_docs.py
  do
    git show "$rev:$src" > "$out/$rev/$src"
  done
  python3 "$out/$rev/research/unchanged_review.py" --pages 10000 > "$out/$rev.json"
done
~~~

Compare the [baseline](index-before.json) and [revised](index-after.json) records. The [script](unchanged_review.py) also prints local elapsed time on standard error so machine-dependent timing stays out of the results. Run `python3 -m unittest test_results` to validate the saved pairs.
