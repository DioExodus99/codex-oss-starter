# When a permanent bookmark lands on the wrong instructions

Try the [two-folder example](../README.md#check-for-misplaced-markers-before-merging) for a quick review. For an existing bookmark, run `python demo.py --history` to see a conflict that disappears before the last commit.

## What the tracer can see

We gave eight devices their own bookmarks in one guide. Every section starts with the same heading, followed by an explicit marker like `<a id="unit-0"></a>`. We tried all 40,320 orders and checked all eight bookmarks against the original guide. The generator knows the device identities even when the text gives a reader no way to tell them apart.

Each row covers 322,560 bookmark checks. A displacement means the address still exists but now points at another device. For each device, 5,040 orders keep it in its original slot. That leaves 8 × (40,320 − 5,040) = 282,240 displacements when the markers stay in their slots.

| Change | Displaced | Correct conflicts | Missed | Unverified |
| --- | ---: | ---: | ---: | ---: |
| Marker travels with instructions | 0 | 0 | 0 | 0 |
| Marker travels and headings change | 0 | 0 | 0 | 0 |
| Marker stays behind, unique text moves | 282,240 | 282,240 | 0 | 0 |
| Marker stays behind, instructions rewritten | 282,240 | 0 | 282,240 | 0 |
| Marker stays behind, instructions identical | 282,240 | 0 | 282,240 | 0 |
| Marker removed | 0 | 0 | 0 | 322,560 |

The [generator](marker_replay.py) checks the proposed destination, landing line, matching heading line and first change. It expands repeated revisions when Git stores identical files. The [saved totals](marker-results.json) show zero extra conflicts in these controls. These synthetic permutations share a template. They cannot estimate accuracy in other projects or measure community use.

**A quiet report cannot certify a bookmark.** A rewrite can erase the match. Identical text can conceal an entire swap. Reusing old text elsewhere can suggest the wrong destination. Check intent before moving a marker. A removed marker is unverified in a trace. In ordinary folder review, a missing referenced anchor is a link problem.

## Reproduce the trace

Run `python research/marker_replay.py` for a quick three-device check. For the full study, use a clone containing the original tracer commit. Run from the project root in a POSIX shell with Python 3.10+ and Git. The script creates temporary bare repositories with one reference commit and up to 840 permutations each.

~~~sh
set -eu
work=$(mktemp -d)
mkdir "$work/research"
cp research/marker_replay.py "$work/research/"
pin=a77f6067c415169306e8f45399cad7aee65b11c1
for file in check_links.py compare_sections.py review_docs.py review_git.py trace_section.py
do
  git show "$pin:$file" > "$work/$file"
done
python3 "$work/research/marker_replay.py" --size 8 --object-format sha1 > "$work/result.json"
diff -u research/marker-results.json "$work/result.json"
~~~

Python 3.12 with SHA-1 and Python 3.13 with SHA-256 produced identical totals on Linux with Git 2.56.1. To repeat the second run, select Python 3.13 and replace `sha1` with `sha256`. Both runs cover the same cases. The table measures history tracing. The newer `--check-markers` review option has [separate tests](../test_marker_review.py).
