# A link can work and still be wrong

A maintainer swaps two sections titled **Setup**. Both original URLs open. Both still land on a heading called Setup. A reader who saved the server instructions now sees the client instructions.

See [which results were rerun on the frozen code](REPLAY.md). Run `python demo.py` from the repository root to reproduce that change, follow the warning and verify a repair. The example uses disposable files. Run `python -m unittest test_results -v` to check the saved research totals offline. To run a fresh comparison against the saved results, use [the contributor replay commands](../CONTRIBUTING.md#compare-a-change-with-archived-measurements).

## What helps a maintainer?

| Situation | What to do | Evidence |
| --- | --- | --- |
| A stable bookmark leads to different instructions | Review with `--check-markers` | [What rewrites can hide](MARKERS.md) |
| A local review and a pull request disagree | Match the base revision, options and exit policy | [Staged review and the action runner](WORKFLOW.md) |
| A guide moved to another folder | Check exact Git renames with `--find-renames` | [Repairing links and checking assets](GIT_PATHS.md) |
| Your editor shows a fix that you have yet to stage | Compare the index to HEAD with `--staged` | [Two Git object formats](STAGED.md) |
| A reader has an old link even after a repair | Check a fixed list with `--bookmarks` | [Six topics and five bookmark controls](BOOKMARKS.md) |
| A small edit touches a large documentation tree | Compare sections only in changed guides after the normal scan | [10,000 linked guides](INDEXING.md) |
| A reader saw a problem that is gone today | Trace the bookmark from a known good commit | [A 1,000-commit history](HISTORY.md) |
| A missing dark-mode image escapes review | Check local image candidates with `python check_links.py .` | [Responsive images and public README replay](PICTURES.md) |
| A heading changed and the file stayed put | Run `python check_links.py . --anchors` | [Five section links in the Question Tree](SECTIONS.md) |
| A section moved under a repeated heading | Prefer distinct headings. When using a permanent name, move it with the instructions. | [Reordering and editing](ORDER.md) |
| An author moved and edited instructions | Try `--follow-edits` and verify the intended topic | [Light edits and the misleading workspace example](EDITED.md) |
| Two HTML markers claim the same name | Check each link to the ambiguous target and give each destination its own name | [Collision study](SECTIONS.md#collision-results) |
| Generic labels hide repairs | Use distinct source headings | [Heading controls and regression replays](HEADING_REPAIRS.md) |
| A review flags links you already fixed | Keep descriptive labels and one link per line where practical | [Repair study](REPAIRS.md#five-topic-results) |
| A quoted example looks like live prose | Insert a blank line before an indented code example | [Quote boundary study](QUOTES.md) |

## What did we observe outside this repository?

[Replaying three merged README repairs](PULL_REQUESTS.md) cleared five missing fragments. Reversing the repairs brought the warnings back. This tests a known change in each document, complementing the extraction comparison below.

[The frozen checker](https://github.com/DioExodus99/codex-oss-starter/tree/74b062b901ac2979c3193ac39245bd25e9c123f3) matched two reference renderers on [22 public project READMEs](READMES.md). Of those, 15 contained local paths. The starting version found 68 of 79 occurrences. The revised version found all 79, including links inside HTML, an indented list and a wrapped label. The test checked extraction. It did not establish whether those targets exist.

Earlier, [three READMEs from the same author](README.md) had matched even before these improvements. The wider collection exposed differences that the earlier sample missed. Neither collection represents all projects.

## What did the controlled tests reveal?

**Stable names help only when they follow the subject.** The [named-section study](ORDER.md#completed-identity-sweep) tried 4,037,912 orderings in six conditions. With every body edited, correctly maintained names recovered every move in the generated guides. Swapping two labels introduced false suggestions in 3,991,678 orderings. Review suggested links before changing them.

**A clean destination list can conceal a stale link.** In [348,480 project comparisons per revision](REPAIRS.md#five-topic-results), matching the surrounding source line removed 233,280 false warnings while retaining 466,560 correct ones. Repeated generic labels accounted for all 77,760 remaining false warnings. The 75% reduction depends on how often the study used ambiguous labels.

**The benchmark can be wrong about a missing file.** In [a test of 5,664 disputed placements](SPEC.md#the-paired-media-result), counting embedded files changed 592 decisions. An independent change to the test filenames produced exactly the same classification on every input. The remaining 96 cases where both renderers disagreed with the checker all shared one boundary. The [paired replay](QUOTES.md#compare-the-individual-corrections) confirmed all 96 corrections.

## How to read these numbers

Each study defines a different unit. A permutation can move multiple sections. A project review can produce multiple warnings. A single Markdown boundary can account for many generated trials. Repeated runs check reproducibility. Adding those counts together would give a misleading impression of independent evidence.

For the earlier work, see [inline links](README.md), [interactions between blocks](INTERACTIONS.md), [the published CommonMark examples](SPEC.md), [placement direction](DIRECTION.md) and [renderer differences](RENDERERS.md). Each study includes commands or links to its input definitions. Some long runs require optional tools. The checker itself uses only the Python standard library.

These studies cannot establish adoption, time saved by maintainers or correctness on every hosting service. A useful next test would ask maintainers to independently label a sample of real documentation changes, including cases where reusing a link for a new purpose was deliberate.
