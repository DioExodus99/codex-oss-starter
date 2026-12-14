# Do staged warnings match the next commit?

The [staged reviewer](../README.md#check-what-you-are-about-to-commit) accepts a Git index instead of a second commit. A working copy can contain repairs you have yet to stage. A pre-commit review needs to see the version you staged.

## What we compared

The [fixture generator](staged_parity.py) sets up a temporary Git repository. It varies seven paths independently, each with four possible states. A fixed eighth document links the example together. The states cover reordering and editing Setup instructions, repairs, deleted files, references, an encoded image name, and empty files. All working files contain a deliberately unrelated link.

The generator follows the same steps for each of the 4⁷ combinations.

1. Read the index bytes and review the staged snapshot against HEAD with explanations and edited-section matching.
2. Check that the index bytes have stayed identical.
3. Create a temporary commit from the same index and compare that commit with the same base.
4. Verify the expected head metadata, remove those differing fields and compare the full reports. The unrelated working-copy link must be absent.

The [tested revision](https://github.com/DioExodus99/codex-oss-starter/tree/311b23652ec69319dec2a5e97049086ca385f8d7) predates the responsive-image and bookmark changes. Both runs used Python 3.12 and Git 2.56.1 on Linux.

| Git object format | Pairs compared | Different reports | New findings | Cleared findings | Possible moves |
| --- | ---: | ---: | ---: | ---: | ---: |
| [SHA-1](staged-sha1.json) | 16,384 | 0 | 35,840 | 30,720 | 6,144 |
| [SHA-256](staged-sha256.json) | 16,384 | 0 | 35,840 | 30,720 | 6,144 |

These are the same 16,384 states repeated under two object formats. Counts of findings are summed across states. The reviewer left the index unchanged in every comparison. Both paths use the same link and section logic, so agreement cannot establish that each warning is correct. The grid uses ordinary resolved indexes with regular files. Separate [unit tests](../test_staged.py) exercise special cases.

## Check after the bookmark changes

We repeated the comparison with [the revision used by the example workflow](https://github.com/DioExodus99/codex-oss-starter/tree/7937c4a24a85e3027fb9fd2dee1a0eb00fd9ef9f). This time we varied the first six paths, keeping the seventh at its base state. That gives 4,096 pairs per run. The [SHA-1 run on Python 3.12](staged-six-sha1.json) and [SHA-256 run on Python 3.13](staged-six-sha256.json) both finished without differences. Each counted 7,168 new findings, 6,912 cleared findings and 1,536 possible moves.

This smaller run checks default staged input with explanations and edited-section matching enabled. It did not pass a bookmark list. See [the bookmark tests](../test_bookmarks.py) for staged and committed reviews with a fixed list. These combinations overlap with the earlier grid, so they are not additional unique scenarios.

## Repeat locally

Run in Bash from a clone with the tested revision. Leave Python assertions enabled. Use a Git version with SHA-256 repository support for the second run. The generator writes objects only in a temporary repository and deletes it on completion.

~~~sh
set -eu
work=$(mktemp -d)
mkdir "$work/research"
cp research/staged_parity.py "$work/research/"
for src in check_links.py compare_sections.py review_docs.py review_git.py
do
  git show "311b23652ec69319dec2a5e97049086ca385f8d7:$src" > "$work/$src"
done
for format in sha1 sha256
do
  python3 "$work/research/staged_parity.py" --width 7 --object-format "$format" > "$work/$format.json"
  diff "research/staged-$format.json" "$work/$format.json"
done
~~~

For the six-path run, replace the revision with `7937c4a24a85e3027fb9fd2dee1a0eb00fd9ef9f`, use `--width 6` and compare with `research/staged-six-$format.json`. Use Python 3.12 for SHA-1 and Python 3.13 for SHA-256 to match the recorded setup.

For a short check on your current copy, use `python3 research/staged_parity.py --width 3`. This varies only the first three paths, for 64 comparisons.
