# Codex OSS Starter

**Catch Markdown links that still work but send readers to the wrong section.** Compare folders, commits or staged changes offline with Python 3.10+. No packages, account or API key required.

[![The same #setup link now opens the client instructions at line 1. The server instructions moved to #setup-1 at line 5.](examples/section-move.svg)](#why-did-this-link-get-flagged)

**Try the link on GitHub** · [Before the edit](examples/before/guide.md#setup) · [After the edit](examples/after/guide.md#setup) · [Where the server went](examples/after/guide.md#setup-1)

[Download and extract the ZIP](https://github.com/DioExodus99/codex-oss-starter/archive/refs/heads/main.zip), then run this in the project folder.

~~~sh
python . review examples/before examples/after --explain --fail-on never --html changes.html
~~~

Open `changes.html`. Look for **0 new problems** and **1 possible move**. Search for `index.md:3` from the terminal output. The link still opens the first Setup heading, but the server instructions moved to the second. Check the suggested destination before editing. Use a fresh report name for each run.

**[Only have docs.pyz?](#try-a-review-without-example-folders)** · [Try the repair challenge](#which-link-survives-the-next-edit) · [Check your docs](TRY.md) · [Review staged files](#check-what-you-are-about-to-commit) · [Add a PR check](#review-a-pull-request-in-ci) · [Share feedback](https://github.com/DioExodus99/codex-oss-starter/issues/1)

<details>
<summary>Browse all commands and examples</summary>

Prefer a permanent name? Open [setup-swap.html](examples/setup-swap.html) from the extracted ZIP and select **Swap**, then **Repair**. This example uses an explicit `#server` marker that moves with the instructions. Run `python demo.py` to check the warning and verify the repair in temporary files.

[Walk through examples](examples/README.md) · [Send a review result](https://github.com/DioExodus99/codex-oss-starter/issues/new?template=review-feedback.md)

| What you want to check | Command |
| --- | --- |
| See where a working link lands after an edit | [Open a comparison in a browser](#compare-two-versions-in-a-browser) |
| See which pages link to a guide | [Explore page connections](#which-pages-depend-on-a-guide) |
| Explore results in a browser | [Create an offline dashboard](#explore-findings-in-a-browser) |
| Investigate a broken link | [Try the Question Tree](#investigate-a-broken-link) |
| Find links before renaming a heading | [List backlinks](#find-links-before-renaming-a-heading) |
| Try a read-only review with Codex | [Prompts and expected findings](CODEX_REVIEW.md) |
| Check bookmarks readers saved outside your project | [Try a fixed list of addresses](#check-readers-saved-bookmarks) |
| Add a summary to a GitHub Actions run | [Example pull request workflow](#review-a-pull-request-in-ci) |
| See why an editor fix can still fail review | [Run the staged demo](#check-what-you-are-about-to-commit) |
| Check every staged file before the first commit | `python review_git.py --staged --empty-base` |
| Check staged changes before committing | `python review_git.py --staged` |
| Review a local pull request branch | `python review_git.py --merge-base main HEAD` |
| Find a renamed Markdown file | [Check for an identical file at a new path](#where-did-the-file-go) |
| Reproduce a broken bookmark and recovery | `python demo.py --history` |
| Find when a bookmark changed | `python trace_section.py guide.md setup HEAD~10 HEAD` |
| Try the server and client example | `python demo.py` |
| Find broken paths and missing or ambiguous Markdown anchors | `python check_links.py . --anchors` |
| See what a proposed change introduces | `python review_docs.py before/ after/` |
| Inspect section moves in one guide | `python compare_sections.py old.md new.md` |

</details>

[Read the findings](research/RESULTS.md) or [inspect the 22 public README comparisons](research/READMES.md). This independent project includes [instructions for Codex](AGENTS.md) and a [pull request template](.github/pull_request_template.md).

## Compare two versions in a browser

Try the included example with Python 3.10 or newer. From the extracted project folder, run

~~~sh
python . review examples/before examples/after --explain --html changes.html
~~~

Open `changes.html`. When an explained move is the only finding, its details open automatically. Follow the dashed line to **Now opens**. Line 1 of `guide.md` now describes the client. The solid line leads to **Check instead**, where the server instructions moved to line 5. Check the suggested `#setup-1` against the page before editing. The command returns 1 because it found the intended warning.

Run the same review on two folders, a branch or the files you have staged for commit.

~~~sh
python review_docs.py before/ after/ --explain --html folders.html
python review_git.py --repo ../my-project --merge-base main HEAD --explain --html branch.html
python review_git.py --repo ../my-project --staged --find-renames --explain --html staged.html
~~~

Try searching for `index.md:3` or `guide.md#setup-1` in `changes.html`. Search covers all pages, including collapsed rows. A source location matches the complete path and line number, so line 3 won’t match line 30. Text in targets and previews remains searchable. When only some findings have a candidate, select **Suggested repairs only** to narrow the list. **Reset** restores all findings. Reports follow your system’s light or dark theme.

Check the heading lines, then choose **Select destination** and press Ctrl+C or Cmd+C. For this example, paste `guide.md#setup-1` inside the Markdown link’s parentheses. The proposed address keeps the original relative path and query. For example, `../API%20guide.md?v=2#setup` becomes `../API%20guide.md?v=2#setup-1`. For section moves involving a saved bookmark, conflicting markers or a destination that cannot be pasted safely, review the anchor instead. The report never edits your files or writes to your clipboard.

The report lists new problems and possible moves. It counts older problems that still exist without listing them again. Add `--explain` for heading lines and match details. The HTML comes from the same comparison as the terminal output, so you can also use `--format json` or `--format markdown`. The usual `--fail-on` policy still applies.

Use a new `.html` filename each time. An existing or unwritable output returns 2. The report works offline and includes paths and link targets. Review it before sharing. For a single folder with all existing problems, use the [snapshot dashboard](#explore-findings-in-a-browser).

### Share one finding in a pull request

~~~sh
python . review examples/before examples/after --explain --fail-on never --html comment.html
~~~

Open `comment.html` and choose **Share this finding** under the diagram. Check the Markdown preview for private paths and query parameters. Choose **Select Markdown**, then press Ctrl+C or Cmd+C. Press Escape to return to the same finding. Nothing is sent automatically.

In this example the note identifies `index.md:3`, shows where `guide.md#setup` lands now (line 1) and suggests checking `guide.md#setup-1` (line 5). On larger reviews, search for any finding, even beyond the first 50 entries per group in `--format markdown`. The preview includes only that row. This also works in snapshot, Git and staged HTML reports in browsers with JavaScript and dialog support.

### Share a result without filenames

~~~sh
python . review examples/before examples/after --explain --fail-on never --html feedback.html
~~~

Open **Share counts only**. Choose **Select counts** and copy the text with Ctrl+C or Cmd+C. This example reports one possible move and zero new problems, even if you filter out every row. With scripts disabled, select the text manually.

The box contains the review type and totals for the full report. It omits paths, targets, headings, search terms and commit IDs. The HTML file itself still contains project details. Review the counts before sharing them. If you [send feedback](https://github.com/DioExodus99/codex-oss-starter/issues/1), add what you expected and whether the warning helped. Nothing is sent automatically.

On Linux, a filename can contain a line break or bytes that Python cannot decode. HTML reports and the page map show these as escapes. For example, a line break appears as `\n`, a literal backslash as `\\` and an undecodable byte `FF` as `\udcff`. For the original paths in a folder comparison, use `python review_docs.py before/ after/ --format json --html review.html` and read the JSON output.

## Explore findings in a browser

From this checkout, create a sample report with five findings in four temporary documents.

~~~sh
python . dashboard --demo --output sample.html
~~~

The command prints the report path after it writes the file. Open `sample.html` in your browser and follow its three-step walkthrough. Search for **README**, expand the result to compare the current and suggested destinations, then explore the sample page connections. The demo ends with an exact command for scanning your own project with repair previews and the page map. When a report has several broken headings, **Suggested repairs only** hides findings without a clear, unique spelling match. For longer reports, browse 25 findings per page. Search and filters cover all pages. Reset returns to the first page and keeps expanded rows open. When the map is included, use **Jump to page connections** to skip the results. The report works without a server. Search and filters require JavaScript. Rows still expand with JavaScript disabled.

To check your own folder, use either the source checkout or a newly built portable archive.

~~~sh
python . dashboard ../my-project --output review.html
python docs.pyz dashboard ../my-project --output portable-review.html
~~~

Choose a new HTML filename each time. Only the requested report is written. The dashboard checks local paths and Markdown anchors in one snapshot. Use the two-version reviewer to detect a working link that changed meaning. Review the report before sharing because it includes source paths and link targets. The example returns 0. For a real scan, 0 means clean, 1 means findings or no Markdown files, and 2 means an argument or output error. A report is still created for exit 1.

### Preview a heading repair

In the demo report, search for `Quick install` or `#quick-install` and expand the missing anchor in `README.md`. The current link ends in `guide.md#install`. The preview shows the matching heading, **Quick install · line 1**, and suggests `guide.md#quick-install` because that ID exists once on the same page and has a similar spelling.

~~~sh
python . dashboard ../my-project --preview --map --output repairs.html
~~~

For your own scan, add `--preview` to include suggested destinations. You can omit `--map`. For generated heading IDs, the preview includes the heading text and source line so you can check the proposed fragment in context. Custom HTML anchors have no heading context to display. The preview points to the same file and keeps the query. It can percent-encode a filename so the suggestion works inside Markdown parentheses. It skips missing files, duplicate IDs, weak matches and close ties. It also rejects character-similar but structurally different IDs: for example, `#server` does not suggest `#observer`, and `#install` does not suggest `#uninstall`. Clear typos such as `#instal` → `#install` and whole-word additions such as `#install` → `#quick-install` can still appear. Repeated references to the same broken ID share a single lookup. No project files are edited and the original finding still counts.

Try a filename with an escaped closing parenthesis. This example copies the suggestion into a temporary page and checks that one link still reaches the heading.

~~~sh
python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from check_links import scan
from dashboard import scan_report

with TemporaryDirectory() as folder:
    root = Path(folder)
    (root / "guide).md").write_text("## Install")
    page = root / "index.md"
    page.write_text(r"[Read](guide\).md#instal)")
    previews = {}
    _, (issue,), _ = scan_report(root, False, previews)
    target = previews[issue].destination
    print(target)  # guide%29.md#install
    page.write_text(f"[Read]({target})")
    hits = []
    _, errors = scan(root, anchors=True, on_valid_anchor=lambda *args: hits.append(args[2]))
    assert hits == [target] and not errors
PY
~~~

The preview keeps numbers intact. If `#api-v2` is missing and the page has only `#api-v1`, the warning stays visible without suggesting a different version. The same applies to numbered duplicate headings such as `#setup-2` and `#setup-1`. A shared word alone is insufficient for a suggestion. For example, `#disable-cache` will not suggest `#enable-cache`, while `#api-v2-instal` can still suggest `#api-v2-install`.

For example, put `## API v1 install` and `## API v2 install` on separate lines in `api.md`. Add `[Install](#api-v2-instal)` and run the preview. It suggests `#api-v2-install` even with v1 on the same page. Add `## API v2 installs` and the two close v2 matches leave the choice to you.

For a generated API reference with many numbered headings, the dashboard groups IDs once per destination page during a preview. The grouping lasts for one scan. A leading zero matters, so `#error-01-respons` can suggest `#error-01-response` but never `#error-1-response`. Run this example to check 120 individual repairs and a second scan with duplicate headings.

~~~sh
python -m unittest -v test_dashboard.DashboardTests.test_numbered_previews_index_each_page_once_and_keep_all_findings
~~~

Check the suggested section before copying the destination. Spelling cannot establish the writer's intent. If the section moved to another page, use the two-version reviewer instead. Regenerate your report from a current checkout or newly built archive to see previews.

### Which pages depend on a guide?

In the dashboard demo, scroll to **Page connections**. The map starts on `guide.md` because two pages link to it. Select `api.md` under **Links to** to see where that guide sends readers. Follow `examples.md` to inspect a missing destination. Select an incoming page to work back toward the source.

~~~sh
python . dashboard ../my-project --map --output connections.html
~~~

To find pages that are hard to reach, try the demo from this checkout.

~~~sh
python . dashboard --demo --output page-map.html
~~~

In **Page connections**, expand **Pages with no incoming links**. The demo lists `README.md` and `changes.md`. Select either page to see its link to `guide.md`. This list includes scanned pages with no links from other scanned pages. A README or a page linked from another site can belong here. The list adds no warnings and stays hidden when empty.

Clear **Find or select a page** or press ↓ in the field to browse without knowing a filename. Type part of a path to search the whole map. The picker shows up to 20 matches at a time. Use ↑ and ↓ to choose, Enter to open a page, or Esc to restore the current path. With a search term and no arrow selection, Enter opens the exact path if present, otherwise the first match. In the demo, type `api`, press ↓ and Enter, then choose **Back** to return. Selecting the current page closes the search without adding a history entry.

Use the arrows below each link list to browse up to 20 connected pages at a time. The two lists scroll independently. Follow a link, then choose **Back** inside the map to return to the same page of results and scroll position. Navigation history lasts until you reload the report. Regenerate older reports to get these controls.

Choose any scanned Markdown page, including one with no links. The map groups direct links by page and lists the source line numbers. Several links on one line share a line number. A missing or excluded destination is marked **Unscanned**. A connection can still have a broken heading, so check the findings before changing files.

The map excludes links within the same page, external URLs and non-Markdown targets. An existing folder named `archive.md/` stays out of the map. Its pages, such as `archive.md/guide.md`, still appear. JavaScript is required for map navigation. Real scans include the map only with `--map` because it reveals paths even for clean documents. This feature requires the current checkout or a freshly built archive.

## Investigate a broken link

From the current checkout, try a temporary example inspired by [The Question Tree](https://github.com/DioExodus99/the-question-tree). No Git setup or API key is needed.

~~~sh
python . diagnose --demo
~~~

Choose **1** to inspect the broken link and **1** again to say the heading changed. The guide shows `#quick-install (line 1)` so you can check the heading in the destination file. Try **1**, then **2** instead to investigate a move to another page.

For a broken `api.md#api-v2-instal` link, the guide can suggest `#api-v2-install` while skipping other versions. It also skips conflicting actions such as `#enable-cache` for `#disable-cache`. You may see up to three spelling hints, including word completions such as `#starting` for `#start`. Only generated headings have line numbers. The guide skips fragments shorter than 3 or longer than 128 characters when looking for hints.

~~~sh
python . diagnose ../my-project
python check_links.py ../my-project --anchors --fail-empty
~~~

The first command checks local files and anchors, then walks through one finding. Type `q` to stop. Similar IDs are spelling hints from the current file. Check the section text before editing. The guide never changes your documents. Run the second command after your repair. A clean scan returns 0, findings or an empty scan return 1, and invalid arguments return 2. The temporary demo expects a finding and returns 0. A newly built portable archive also supports `python docs.pyz diagnose .`. Earlier pinned downloads predate this command.

[GitHub checks](https://github.com/DioExodus99/codex-oss-starter/actions/workflows/checks.yml) are configured to run the tests, link scans and a same-folder comparison on Ubuntu with Python 3.10 and 3.14 for pushes and pull requests to main.

## Find links before renaming a heading

Before changing **Install** to **Quick Install**, find the pages that still send readers to the old heading. From this checkout, point the checker at your project.

~~~sh
python check_links.py ../my-project --backlinks "README.md#install"
python check_links.py ../my-project --backlinks "README.md#install" --anchors --format json
~~~

For a README with an install badge and a text link, plus a security guide that links back to it, the first command might show

~~~text
README.md:1: #install
README.md:2: #install
SECURITY.md:1: README.md#install
Backlinks: 3.
Markdown files: 2. Problems: 0.
~~~

Use a path relative to the scanned folder. Omit the fragment to find links to the whole file, including its sections. The checker compares decoded local paths and exact fragment IDs. It lists each occurrence even after the target disappears. JSON adds a `backlinks` array with `source`, `line` and the original `target`. Matches are informational by default. Normal scan warnings and exit codes still apply across the entire folder. Add `--anchors` to catch stale headings after editing.

Try it here with `python check_links.py . --backlinks "README.md#contribute"`. This searches links in scanned documents only. It cannot see bookmarks saved in browsers.

### Check a migration before merging

Repeat `--backlinks` to search several destinations in one scan. Each link occurrence appears once, even when both the file and its section match.

~~~sh
python check_links.py . --backlinks "guide.md#setup" --backlinks "guide.md#first-installation"
~~~

If the old Setup heading now describes the client, a server link can still pass `--anchors`. Once your team decides to retire that address, use this check in CI.

~~~sh
python check_links.py . --anchors --backlinks "guide.md#setup" --fail-on-backlinks --fail-empty --format json
~~~

A match now exits with 1 and sets `backlink_failure` to `true`, even when `problems` is zero. Only use this rule when **all** links to the watched destination should go. The checker cannot tell which links intentionally point at the client. With no matches, normal scan results still determine the exit code. The flag requires `--backlinks` or `--links-into`.

### Which pages link into a folder I want to move?

Run this from a current source checkout to try it on the bundled examples.

~~~sh
python check_links.py . --links-into examples/after
python check_links.py . --links-into examples --links-into examples/after --format json
~~~

The second command checks both folders in one pass. A link from outside `examples` to `examples/after/guide.md` appears once. A link from elsewhere in `examples` to the same guide also counts because it crosses into `after`. Navigation within `after` stays out of the report.

For a project with a directory of numbered reports, find links from outside the directory before moving it. For example, a project README might link to `phases/README.md`, which in turn links to twenty reports inside `phases`. Only the link from the project README appears. Links directly to the folder, nested files and non-Markdown assets count too.

~~~sh
python check_links.py ../my-project --links-into phases --links-into results --format json
~~~

Use paths relative to the scan root. An exact `--backlinks phases` search only matches the folder itself. Each `--links-into` search includes descendants and excludes sources inside that folder. Combine searches in one scan. Each matching occurrence appears once in `backlinks`. A missing folder is allowed so you can check for references left after a move. Add `--fail-on-backlinks` to block those references in CI.

This lists links coming in. Check outgoing relative links and anchors separately with `--anchors` after a move. Use the current checkout for this feature. The earlier pinned single-file downloads predate it.

## Try it

Use Python 3.10 or later. The checker uses only the standard library. From a terminal, run

```sh
git clone https://github.com/DioExodus99/codex-oss-starter.git
cd codex-oss-starter
python demo.py
python check_links.py .
python -m unittest -v
```

[The demonstration](demo.py) builds two temporary folders, moves the server instructions, verifies the warning and tries the suggested repair on a disposable copy. It removes both folders when finished. The checker and review commands leave your files untouched.

**Can a clean review miss a reader's problem?** Run `python demo.py --history` from this checkout with Git installed. A reader's server bookmark opens the client instructions for two commits, works again, then loses its file for one commit. Both endpoints are clean. You should see three commits to review and two intervals. The demo checks its own results and exits successfully when it reproduces those warnings. It creates and removes a temporary Git repository. No commits are added to your project.

On Windows, you can replace `python` with `py`. To check another project, run `python check_links.py "../my-project"` from this folder.

If a guide still points to a deleted image, the checker prints the source file, line number and target. For example,

```text
docs/guide.md:2: missing: fig.png
```

Fix the path or restore the image, then rerun the command. Exit codes are 0 for a clean scan, 1 for reported problems and 2 for invalid arguments. Check the file count to confirm the scan covered your docs.

### Carry the reviewer as one file

For all eight commands, [build the tested toolkit](TRY.md#try-the-full-reviewer) with the dashboard and staged demo. The older downloads below are available for reproducing earlier results.

For a fixed version with both Git demos, [download the workflow toolkit source](https://github.com/DioExodus99/codex-oss-starter/archive/b465e65f873e0cd84b9c23c7bb47caa920180efd.zip) or [inspect its files](https://github.com/DioExodus99/codex-oss-starter/tree/b465e65f873e0cd84b9c23c7bb47caa920180efd). Extract it and run `python build_tool.py docs.pyz` from the extracted folder. On Windows, you can use `py` instead of `python`.

The builder prints a SHA-256 digest. For that version, the generated **docs.pyz** should have digest `bbabfc1f041242ffe1f0ce3286f79acd81dccbb090437f2201e8fdba20c476ed`. This covers the built file only. The [earlier portable quick start](TRY.md#run-the-portable-reviewer) has its own download and checksum.

From the project folder, run `python . --help` to see every command or `python . demo` to try the section swap. To take the same commands to another checkout, build a portable Python zip application.

~~~sh
python build_tool.py docs.pyz
python docs.pyz demo
python docs.pyz check ../my-project --anchors --fail-empty
python docs.pyz review examples/original examples/edited --follow-edits --fail-on new
~~~

Copy just `docs.pyz` wherever you need it and run it with Python 3.10 or later. There are no packages to install. The `git` and `trace` commands also need Git and local history. The examples folder stays in this repository. The built-in demo creates its own temporary examples.

| Portable command | Equivalent script |
| --- | --- |
| `python docs.pyz check` | `check_links.py` |
| `python docs.pyz dashboard` | `dashboard.py` |
| `python docs.pyz diagnose` | `diagnose.py` |
| `python docs.pyz compare` | `compare_sections.py` |
| `python docs.pyz review` | `review_docs.py` |
| `python docs.pyz git` | `review_git.py` |
| `python docs.pyz trace` | `trace_section.py` |
| `python docs.pyz demo` | `demo.py` |

Add `--help` after a command to see its arguments. A bundle built from this checkout also supports `python docs.pyz demo --staged` and `python docs.pyz demo --history`. The [earlier download](TRY.md) predates the staged and history demos, marker tracing, summaries and rename hints. [The builder](build_tool.py) takes only the nine named Python files and the MIT license. It prints a SHA-256 digest, refuses to overwrite an existing file and skips unrelated workspace files by design. Use a new output name when rebuilding. Inspect the archive with `python -m zipfile -l docs.pyz`.

You can choose a new filename, for example `python build_tool.py "Review docs 東京.pyz"`. If your terminal cannot print a character, the builder escapes it on the checksum line. The actual filename stays as typed. Open it with `python "Review docs 東京.pyz" demo --staged`.

### Try a review without example folders

With just a freshly built archive and Python, run

~~~sh
python docs.pyz demo --report first-review.html
~~~

From the source folder, use `python . demo --report first-review.html` instead. Choose a fresh filename. The demo creates temporary guides, checks the original warning and verifies the repair. It needs no Git or project files.

Open `first-review.html` and search for `index.md:1`. In this example the server section has a named marker. The old link opens client instructions on line 1. **Check instead** points to the server on line 6. Choose **Share this finding** to preview a Markdown note labeled **Synthetic demo**. The original warning stays visible so you can inspect it after the test passes.

### Which link survives the next edit?

Two links reach the server instructions today. Tomorrow someone swaps the two Setup sections back. Which link would you put in a pull request?

~~~sh
python . demo --html challenge.html
~~~

Open `challenge.html` and choose `guide.md#setup-1` or `guide.md#server`. Try the other link to compare outcomes. Unlike the first example, these sample guides include a named marker inside each section. The demo runs both repairs against temporary guides before writing the answers to one offline, script-free file. It exits 0 when the checks match expectations. Use a fresh filename each time.

### Share a demo without sharing your files

Build the archive from this checkout, then copy just `docs.pyz` to a new folder. Run these commands there. Only the staged example needs Git.

~~~sh
python docs.pyz demo --html challenge.html
python docs.pyz dashboard --demo --output sample.html
python docs.pyz demo --staged
~~~

Send a teammate `challenge.html` to try both repairs or `sample.html` to explore five synthetic findings and the page map. Neither file includes a scan of your project. The dashboard and staged demos show a command starting with `python docs.pyz` for trying your own project. If you renamed the archive, substitute its filename. Reports generated from real files can contain private paths and destinations.

## Try it on a pull request

With Git and Python 3.10+ installed, point [the Git reviewer](review_git.py) at a local clone. Both revisions must already exist there. For example, with a proposed branch checked out in a sibling repository whose base is `origin/main`, run this from the checker folder.

~~~sh
python review_git.py --repo ../my-project --merge-base origin/main HEAD
~~~

This compares the common ancestor with the proposed commit. It leaves the current branch, staged changes and untracked files alone. To compare two exact commits, omit `--merge-base`. For example, to inspect the most recent commit in this checkout, run

~~~sh
python review_git.py HEAD~1 HEAD --format json
~~~

When branches merge each other's changes independently, Git can find two equally good starting commits. A broken link can look new against one and pre-existing against the other. In that case `--merge-base` stops with exit code 2. For a branch based on `main`, run `git merge-base --all main HEAD` in the project. Inspect the candidates, then replace `BASE_ID` in `python review_git.py BASE_ID HEAD` with the chosen commit ID. To try both outcomes in a temporary repository, run this from the checker folder.

~~~sh
python -m unittest -v test_git.GitReviewTests.test_multiple_merge_bases_require_an_explicit_comparison
~~~

If a tag and a branch both use `release`, Git can silently choose the tag when warnings are disabled. The reviewer and bookmark tracer stop with exit code 2 when Git reports a name collision, even with `--fail-on never` on a review. Choose a full commit ID or spell out the ref. For example, to compare the release branch with the current commit, run

~~~sh
python review_git.py --repo ../my-project refs/heads/release HEAD
~~~

Use `refs/tags/release` for the tag. To try both outcomes in a temporary repository, run `python -m unittest -v test_git.GitReviewTests.test_branch_tag_collision_requires_a_qualified_revision` from this checkout.

The JSON includes both resolved commit IDs, new problems, possible section moves and the number of findings that disappeared. By default, exit 0 means no new warnings, 1 means review the changes, and 2 means the comparison could not run. Start with an advisory check. A move can be intentional, and a missing warning may mean someone deleted the link.

The reviewer writes only the scanned Markdown documents to temporary directories. It checks other files against Git's in-memory list of paths. For example, a link to `assets/my%20plot.png` requires the tracked file `assets/my plot.png` with that exact spelling. A link to `assets/` needs at least one tracked regular file below it. No image bytes or empty asset placeholders are needed. The reviewer skips symlinks and submodules and does not download missing history. Both revisions need at least one scanned Markdown file. Large trees still need memory for the two inventories. Use [the folder comparison](#review-a-documentation-change) for uncommitted edits.

Git reviews read each distinct Markdown file's contents from Git once per comparison. For example, `docs/help.md` and `archive/help.md` can contain the same `[icon](icon.png)` link. If you delete only `archive/icon.png`, `python review_git.py --staged` still flags only the copy under `archive/` once the deletion is staged. The reviewer checks each path separately and reuses content only in temporary files. On filesystems without hard links it copies the bytes instead.

In a long API index, links to `guide.md#run` and `guide.md#stop` share the path lookup within one Git snapshot. Each fragment and line still gets checked separately. Try `python review_git.py --staged --format json` after staging a heading deletion to see every affected occurrence. The bounded cache lasts for one comparison. Ordinary folder scans still check each path against the live filesystem.

Git reviews skip Markdown inside `node_modules`, `.venv`, `__pycache__` and `.git` before decoding filenames. For example, an unsupported name under `tools/.venv/` cannot block a review of `docs/guide.md`. Links to tracked files and directories there still get path checks. A folder named `node_modules-extra` is scanned normally.

### Check what you are about to commit

**Try it without touching your checkout.** With Git installed, run this in the extracted project folder.

~~~sh
python . demo --staged --html staged-tour.html
~~~

Open `staged-tour.html`. Start with **Save only**. Both repairs are in the editor, yet the staged help link is broken and `#server` still opens the client instructions. Choose **Stage index.md** to fix the help link, then **Stage both files** to restore the server instructions. Use the arrow keys to switch choices. **Compare all five checks** shows what the reviewer measured at each step.

The demo creates and removes a temporary Git repository. It needs no account, global Git identity or remote. The HTML works offline without JavaScript or Git once built. Run `python docs.pyz demo --staged --html portable-tour.html` with a bundle built from this checkout. Omit `--html` and the filename for terminal output alone.

| What you see in the demo | New problems | Possible moves |
| --- | ---: | ---: |
| Stage the first three files | 0 | 0 |
| Rename a help page and swap server and client instructions | 1 | 1 |
| Save both fixes in the editor | 1 | 1 |
| Stage the corrected help link | 0 | 1 |
| Stage the restored server instructions | 0 | 0 |

Git commits what you stage. If a warning surprises you, inspect `git diff --cached` for staged changes and `git diff` for edits that still need review. Stage only the fixes you want to include.

Stage files as usual, then run either command from your project with the path to a trusted copy of the reviewer.

~~~sh
python ../codex-oss-starter/review_git.py --staged --explain
python ../codex-oss-starter/review_git.py --staged --explain --html ../staged-review.html
~~~

For the second command, open `../staged-review.html` and expand **Staged snapshot**. If your editor already shows the fix, use the two Git commands there to check which edits are still unstaged. After staging the intended fix, run the review again with a new output name.

Both commands compare the Git index with `HEAD`. A fix saved only in your editor leaves the warning in place. Untracked files, unstaged edits and intent-to-add placeholders do not count. A genuinely staged empty file does count. The command reads the local index without writing a tree, switching branches or changing what is staged.

Use `python docs.pyz git --staged --repo ../my-project --format markdown --fail-on new` from a folder containing the portable tool. To compare with a different local base, use `python review_git.py --staged main`. The staged mode cannot take a second revision or `--merge-base`. It requires a non-bare repository, an existing base commit and a resolved index. In this default mode both versions need at least one Markdown file. It reads the repository's normal index and ignores an alternate `GIT_INDEX_FILE`.

From a receive hook, use `python review_git.py --repo ../other-project --staged` to review a separate checkout. Git can give the hook temporary access to incoming objects and limit how far back it sees history. When the hook sets `GIT_DIR`, the reviewer and tracer keep those settings for the receiving repository and ignore them for a separate clone.

For example, a hook on a shallow clone can still review `HEAD~1` in a full clone. The selected checkout must have the parent locally. Linked worktrees of the same repository share its history limits, even when the hook starts in a linked worktree. Try both cases from the checker folder using temporary repositories.

~~~sh
python -m unittest -v test_git.GitReviewTests.test_foreign_hook_history_does_not_hide_a_parent
python -m unittest -v test_git.GitReviewTests.test_receiving_repository_keeps_its_shallow_boundary
~~~

A hook can supply a relative `GIT_SHALLOW_FILE` or `GIT_GRAFT_FILE`. The path starts in the hook's working directory, even when `--repo` selects a linked worktree. Run this example to see both staged review and bookmark tracing reject a parent hidden by the hook. Both commands exit with 2 and leave the history file unchanged.

~~~sh
python -m unittest -v test_git.GitReviewTests.test_relative_hook_history_follows_the_caller_across_worktrees
~~~

The same rule applies to incoming commits. A hook can use relative paths in `GIT_OBJECT_DIRECTORY` and `GIT_ALTERNATE_OBJECT_DIRECTORIES`, including a Git-quoted alternate that contains the list separator. This example creates a temporary incoming commit, checks a linked worktree for a staged broken link and confirms that a separate clone cannot see the incoming commit.

~~~sh
python -m unittest -v test_git.GitReviewTests.test_hook_relative_objects_follow_the_caller_only_in_the_receiving_repo
~~~

If your Git configuration points `diff.orderFile` at a missing file, staged review still works. The reviewer ignores that display order for its own command and leaves your settings alone. To inspect the staged filenames with the same override, run this in your project.

~~~sh
git diff --cached -O/dev/null --name-only
~~~

If Git cannot read the index, the reviewer exits with 2 even with `--fail-on never`. A failed scan cannot confirm that the staged links work.

JSON uses `head_kind` equal to `index` and `head_commit` equal to `null` because staged changes have no commit ID yet. The regular two-commit report is unchanged.

#### Linked worktrees and sparse checkouts

Point `--repo` at the worktree whose staged files you want to check. For example, if you staged an edit in a second worktree named `docs preview`, run this from the tool folder.

~~~sh
python review_git.py --repo "../docs preview" --staged --explain
~~~

Each worktree has its own index. With a sparse checkout, the reviewer can still check a link from `docs/start.md` to `../manual/ref.md#options` when the tracked manual is outside the visible folders. The required Git objects must already be local. The reviewer leaves the sparse checkout unchanged and never fetches missing objects.

#### Before the first commit

From a new project, stage at least one Markdown file. Run this command with a trusted copy of the tool outside the project.

~~~sh
python ../codex-oss-starter/review_git.py --staged --empty-base --format markdown
~~~

This checks the **entire index** against an empty tree. It works before the first commit and when adding the first Markdown file to an existing repository. It also reports pre-existing problems in unchanged staged content. It needs no commit, writes no Git objects and leaves the index alone. Use ordinary `--staged` after the first commit to see only new problems.

For example, stage a README linking to `guide.md#setup`. A file that exists only in the editor is still missing from this review. Stage the guide with a Setup heading and run the command again. A clean review exits with 0. An index with no Markdown exits with 2 even under `--fail-on never`.

An empty base has no previous addresses to compare. Omit `--bookmarks`, `--merge-base` and all revision arguments. There are no rename or section move suggestions. In JSON, `base_kind` is `empty`, `head_kind` is `index`, and both commit IDs are `null`.

### Check readers' saved bookmarks

A support email links to the second Setup heading in a guide. You update every link in the project after reorganizing the guide. Anyone opening that old email still lands on the wrong instructions.

Save the addresses you want to keep working in a UTF-8 text file, one local `path.md#anchor` per line. Use paths from the project root. Try the [one-line example](examples/bookmarks.txt) with the two sample folders.

~~~sh
python review_docs.py examples/before examples/after --bookmarks examples/bookmarks.txt --explain --fail-on new
~~~

The report adds a second warning. The project's link to `#setup` now lands on client instructions. The saved client link, labeled `<bookmarks>:1`, now lands on server instructions. Check the suggested `#setup` for the client. If readers cannot update an old bookmark, consider keeping the original section order or providing a stable named destination before publishing a link.

Use the same list with commits or staged changes. The list comes from the path you pass on your machine and stays fixed for both versions.

~~~sh
python review_git.py --repo ../my-project --staged --bookmarks saved.txt
python review_git.py --repo ../my-project --merge-base main HEAD --bookmarks saved.txt
~~~

Blank lines are ignored. Use local paths without query strings, parent traversal or external URLs. Each bookmark must resolve to a unique anchor in the base version. Invalid input exits with 2 even in advisory mode. A missing file or heading in the new version counts as a new problem. A possible move follows the normal review policy. JSON adds `bookmark_count` when a list is supplied. Reports can include these addresses, so use public examples when sharing. This check cannot detect every rewrite or tell you which links readers have saved.

### Where did the file go?

Suppose you moved `guide.md` to `manual/quick start.md`. A link to `guide.md#setup` now fails. Git reviews can look for exactly the same file at a new path.

~~~sh
python review_git.py --repo ../my-project --staged --find-renames
python review_git.py --repo ../my-project --merge-base main HEAD --find-renames --format json
~~~

A new missing link in a root document can now include the suggestion `manual/quick%20start.md#setup`. Check the destination before replacing anything. In JSON, look for `suggested_target` on the finding. The original failure still counts toward the exit status. The command leaves files untouched. Combine it with [saved bookmarks](#check-readers-saved-bookmarks) to check addresses shared outside the project.

The reviewer requires one eligible Markdown path with those exact bytes on each side. The old file must disappear and the new path must be newly added. Rewrites, duplicate copies and missing or ambiguous target headings suppress the suggestion. Both the dashboard and Git review skip a suggestion if the query would break the pasted Markdown link. The warning stays visible. A unique file match cannot establish intent.

What if `guide.md` becomes a folder? Folder and Git comparisons report `expected Markdown file` when the same source still links to a section verified in the old file. A deliberate folder link like `guide.md/` stays valid. Git can suggest the moved page for both links and saved bookmarks. Try this disposable staged and committed example from the checkout.

~~~sh
python -m unittest -v test_renames.RenameTests.test_directory_at_old_path_does_not_hide_a_moved_section
~~~

If you need the commit where a bookmark first lost its file, try `python trace_section.py --repo ../my-project guide.md setup HEAD~10 HEAD --find-renames`. This checks the file inventories around the **first disappearance** for a matching document. Look for `suggested_document` in JSON. The hint identifies the identical file at that commit, even if its contents had changed since the base. The trace keeps watching the original bookmark so it can see the old path come back.

### Why did this link get flagged?

Open [the original link](examples/before/guide.md#setup) and [the same link after the edit](examples/after/guide.md#setup). Which one starts the server? The two [original](examples/before/index.md) and [revised](examples/after/index.md) source links are identical. Only the order of the instructions changed.

To reproduce this comparison, run `python review_docs.py examples/before examples/after --explain`. For a local branch use `python review_git.py --merge-base main HEAD --explain`. The example prints

~~~text
index.md:3: check guide.md#setup (review #setup-1) [guide.md before line 1, now lands on line 1, same section body on line 5]
~~~

Open the old guide at line 1. In the new guide compare lines 1 and 5. The link still opens line 1, but the instructions that used to be there appear at [line 5](examples/after/guide.md#setup-1). Check which instructions the author intended before changing the link.

The line numbers in `--explain` and history traces count LF, CRLF and CR line endings. A Unicode line separator (U+2028) pasted into a paragraph stays on the same source line. For example, if a single line of notes contains that character and the next line starts with `## Setup`, the reviewer reports the heading on line 2.

With `--format json --explain`, each possible move has an `evidence` object. Its one-based heading lines are `before_line` in the old guide and `landing_line` and `matched_line` in the new guide. With the default matching rules, the `match` value is `exact_body` for a unique matching heading slug and section body or `explicit_anchor` for a unique marker that can travel with edited instructions. This option adds no body excerpts and leaves the findings and exit status unchanged.

### Follow a section through small edits

What if the author swaps two Setup sections and changes one of the three server instructions? Compare the [original](examples/original/guide.md) and [revised](examples/edited/guide.md) guides. Try both commands from this checkout.

~~~sh
python review_docs.py examples/original examples/edited
python review_docs.py examples/original examples/edited --follow-edits --fail-on new
~~~

The first review finds no move. The second reports two unchanged lines pointing to the section that starts at line 7. This advisory command exits successfully because the destination still exists. See [the source link](examples/edited/index.md) and [the proposed destination](examples/edited/guide.md#setup-1).

Use `--follow-edits` with `review_git.py`, `review_docs.py` or `compare_sections.py`. It keeps exact matches and explicit names first. For other unmarked sections with the same normalized heading, it looks for at least two unchanged lines in order, each containing at least 12 letters or digits. It ignores surrounding whitespace and blank lines. Each matching line must occur only once under that heading in each version. The matched lines must cover at least two thirds of the nonblank lines in both sections. Conflicting unique matches across sections cancel a suggestion.

This option includes explanations for folder and Git reviews. For a partial match JSON uses `evidence.match` equal to `unchanged_lines` and `evidence.matched_lines` for the count. The single-file comparison includes `matched_lines` directly on each partial match.

**Check the proposed destination before editing.** A pair of instructions copied together can point to the wrong topic. Full rewrites and heavily repeated boilerplate may give no signal at all. See [the experiment and counterexample](research/EDITED.md). For pull requests start with `--fail-on new` to keep possible moves advisory. The single-file comparison always exits 1 when it finds a move.

### Find the first commit to review

A working bookmark can change destinations on Monday and return to its original destination on Wednesday. Comparing just those endpoints misses what readers saw on Tuesday. [Trace one heading](trace_section.py) from a known good commit through a local Git history.

~~~sh
python trace_section.py --repo ../my-project docs/guide.md setup HEAD~10 HEAD
~~~

For a longer investigation, try `python trace_section.py --repo ../my-project "docs/Quick Start.md" setup HEAD~999 HEAD --limit 1000 --format json` if the branch has 1,000 first-parent commits. The tracer compares adjacent revisions in a single Git request and reads each distinct Markdown version once, in batches of up to 32. Returning to a previous version still produces an event. File permissions alone do not change the trace. Use the exact path from the repository root, even when running from a subfolder.

If the first folder starts with a dash, put the options first and use `--` to end them. For example, to look for an identical copy when a guide disappears, run

~~~sh
python trace_section.py --repo ../my-project --find-renames -- "-start/demo/README.md" setup HEAD~4 HEAD
~~~

Quote the whole path to protect spaces and wildcard characters from the shell. A move with an edit can leave the path unavailable without a suggestion. See [the path checks on 22 public READMEs](research/HISTORY.md#what-if-the-path-looks-like-an-option).

An untracked build folder named after the head commit's full ID can make Git interpret that ID as a path. The tracer separates the revision from the path list. Try `python -m unittest -v test_trace.TraceTests.test_untracked_build_named_after_head_cannot_block_history` from the checker folder to reproduce this case in a temporary repository.

For a self-contained demonstration, run `python research/history_replay.py`. See [the 1,000-commit replay](research/HISTORY.md).

Use a repository-relative Markdown path and a generated heading fragment or a supported explicit marker. You can also pass a quoted fragment such as `'#setup'`. The original section needs a unique body under its normalized heading or a unique [explicit marker](#find-valid-links-that-lead-to-the-wrong-section). For each version the tool compares against that original identity. It never adopts the contents of a different landing as its new baseline.

| Status | What to review |
| --- | --- |
| `same` | The bookmarked heading still matches the original evidence. |
| `moved` | The bookmark lands on another heading. Check the suggested anchor and line. |
| `conflict` | A permanent marker still works, but the original instructions appear in a different section. Review both locations. |
| `unresolved` | The original heading address is absent or ambiguous, but the section was located. |
| `unverified` | The original evidence is missing or ambiguous. Editing the body alone can do this. |
| `unavailable` | The path no longer holds a tracked regular file. Check for a rename or removal. |

The trace checks the base, then follows first-parent history to the head. On a merge it sees the integrated version. It does not follow renames, side branches or uncommitted work. It records the base and changes of the file's Git blob, including a disappearance or return. It reads only this path from local history. The default range limit is 100 commits including both endpoints. Set `--limit` up to 1,000. A missing base or an overlong range is an error, so a partial trace cannot be mistaken for a clean one.

Exit 1 means at least one revision needs review, even if the final bookmark is correct. Exit 0 means all matched, and 2 indicates invalid input or a failed trace. Use `--format json` for the full commit IDs, first flagged revision and events without the section prose. To avoid carrying a guess through history, this command uses exact matches and explicit markers only.

### When did the warning clear?

A long trace can include unrelated commits and several changes of status. Use `--summary` for a compact text report, or `--format markdown` for a table suitable for a job summary.

~~~sh
python trace_section.py --repo ../my-project guide.md setup HEAD~9 HEAD --format markdown
~~~

Each interval starts at the first warning and ends at the last consecutive commit with a warning. **Next match** shows the first commit where the original evidence matched again. An interval still open at the last revision says “Open at head”. An unrelated commit counts toward an ongoing interval even when the guide did not change.

In [the ten-commit example](research/HISTORY.md), commits 3–6 form one interval. The guide was missing at commit 8, creating a second interval. The final bookmark matched again. The result still exits with 1 because there were warnings during the range. These are counts of commits. They cannot establish how long a change was deployed or how many people encountered it.

Text and Markdown keep the first and last 25 intervals on long traces. For the complete event details, any rename suggestion and all intervals with full commit IDs, combine `--format json --summary`. Without `--summary`, the JSON stays unchanged.

### Did the marker move with the instructions?

A guide has two Setup headings. The first has a line containing only `<a id="server-setup"></a>`, followed by the server instructions. A writer swaps the instructions without moving that marker. A link to `#server-setup` still opens, but now the client instructions follow it.

~~~sh
python trace_section.py --repo ../my-project guide.md server-setup HEAD~5 HEAD --format json
~~~

Use the [supported marker form](#find-valid-links-that-lead-to-the-wrong-section) on the first nonblank line below a heading. A direct marker trace adds `address_kind` equal to `marker` to JSON. A unique marker that travels with the instructions stays `same` even if the heading is renamed. If the marker disappears, becomes ambiguous or loses its supported placement, the trace reports `unverified`.

A `conflict` requires the original nonempty body under the same normalized heading title to appear exactly once in each version, after removing the leading marker. The original marker must still point elsewhere. Check `landing_line` for the marker and `matched_line` for the other heading. A replacement anchor appears only if unambiguous. Editing the text or repeating it can hide a conflict. A writer may also have intentionally reused the text. A `same` result for a marker confirms its presence without this specific conflict. It cannot prove that the intended meaning stayed the same.

If the bookmark uses a generated heading like `#setup`, add `--check-markers` to check the original instructions as well as the marker. For example, run `python trace_section.py --repo ../my-project docs/guide.md setup HEAD^ HEAD --check-markers --format json`. When the two disagree, the event includes `"match": "heading_marker_conflict"`. Its status follows the heading above the original text. Without this option, a marked heading follows its marker. Direct marker traces always check for conflicts.

### Check for misplaced markers before merging

[Open the original server link](examples/markers-before/index.md#server) and [the same address after editing](examples/markers-after/index.md#server). The second link still works. It now takes readers to client instructions. Compare both folders without creating a Git history.

~~~sh
python review_docs.py examples/markers-before examples/markers-after --check-markers --fail-on new
python review_git.py --repo ../my-project --staged --check-markers --format json
~~~

The first command should find zero new problems and one possible move. The words “review #client” point to the location of the original instructions. **Keep the public server link and move the server marker back with the server instructions.** Changing the link to `#client` would leave existing bookmarks behind.

For a direct marker like `#server`, JSON reports `marker_conflict` with the old and current marker lines and the heading above the original text. The warning uses the same exit policy as other possible moves. Missing or duplicated markers go through ordinary anchor checking.

**What if readers saved the heading instead?** Try both generated IDs with the [saved bookmarks](examples/marker-bookmarks.txt).

~~~sh
python review_docs.py examples/markers-before examples/markers-after --check-markers --bookmarks examples/marker-bookmarks.txt --fail-on new
~~~

Expect three warnings. In addition to the marker warning, `#setup` now opens the client section and `#setup-1` now opens the server section. For these two links, `heading_marker_conflict` points to the heading above the original instructions. If only the markers traded places, both heading links would still be correct. A repaired link can use either unambiguous address for the intended section.

This check requires the same nonempty text to occur exactly once under the same normalized heading in each version, after removing the leading marker. The marker must still exist and point elsewhere. [Rewritten or identical instructions can hide a move](research/MARKERS.md), so check those by hand.

### Review a pull request in CI

**First pull request?** Copy [the advisory workflow](examples/review-advisory.yml) to `.github/workflows/review-docs.yml` in a project with Markdown on both branches. Open the **Preview Markdown changes** run summary to see what changed. Findings leave the job green. A setup error still fails the job. This example uses a [tested revision](https://github.com/DioExodus99/codex-oss-starter/tree/be9172cddd11460d407fef50896564267dd98bb2) and never posts comments.

To preview the same report locally, run this from the reviewer folder with Git installed. Replace the path and base branch with your own. Both revisions must already be available in the target project.

~~~sh
python review_git.py --repo ../my-project --merge-base main HEAD --format markdown --explain --fail-on never --check-markers --find-renames
~~~

If the warnings are useful, change `fail-on` to `'new'` to fail on newly broken links. Possible section moves remain advisory. The examples request read-only access, check out full history and pin the actions to specific commits. No separate token is needed. The review runs offline once Actions has fetched the tools and repository.

If checkout fails with `mismatched algorithms: client sha256; server sha1`, the reviewer has not started. The examples set `GIT_DEFAULT_HASH: sha1` only on the checkout step so a fresh local repository matches a SHA-1 remote even on a runner that defaults to SHA-256. Use a clean workspace when retrying. This setting does not convert an existing repository.

For projects using earlier pins, choose one of these alternatives.

| Example | When to use it |
| --- | --- |
| [Review with hints](examples/review-with-hints.yml) | You want to see misplaced markers and suggestions for identical files that moved. [Inspect the pinned runner](https://github.com/DioExodus99/codex-oss-starter/tree/bb95b61fdf7549e7f4a67269771c70b474c7c3eb). |
| [Original review](examples/review-workflow.yml) | You want the earlier pinned behavior. The two new inputs are unavailable in this version. |

The [optional composite action](action.yml) compares the merge base with the proposed commit. Supply full commit IDs as `base` and `head` and check out enough history to find their common ancestor. Use Linux with Bash, Git and Python 3.10+. The [runner](review_action.py) writes a job summary and exposes three counts as step outputs, `new-problems`, `possible-moves` and `cleared`. By default, `fail-on` is `new` and `follow-edits` is `false`. Try `fail-on: never` while evaluating the signal. Run `python -m unittest test_action` for local runner tests. To compare all policy outcomes, use `python research/recheck.py workflow` as described in the [contributor guide](CONTRIBUTING.md#compare-a-change-with-archived-measurements).

The hints example turns on `check-markers` and `find-renames`. Both default to `'false'` in the current action. A [marker conflict](#check-for-misplaced-markers-before-merging) counts as a possible move. Check whether the marker belongs with the original instructions before changing any links. A [rename hint](#where-did-the-file-go) still counts as a new problem until the missing link is fixed. Both appear in the job summary. Only counts go to the step log.

For a local preview, run this from your project with the same base and proposed revisions. The local reviewer normally exits with 1 for either kind of warning, so use `--fail-on new` to match the action default. See [how 168 reviews changed exit status without changing any findings](research/WORKFLOW.md).

~~~sh
python3 ../codex-oss-starter/review_git.py --merge-base main HEAD --format markdown --explain --fail-on new --check-markers --find-renames
~~~

You can also track [saved bookmarks](#check-readers-saved-bookmarks) directly in the action's `with` block. Replace these lines with public destinations that exist at the merge base. The input takes literal addresses. A filename pointing to a list will fail validation. Leave it out when you only want to review links in the project.

~~~yaml
bookmarks: |
  guide.md#setup
  guide.md#setup-1
~~~

#### When a review exits with 2

A setup error leaves the review incomplete, even under `--fail-on never`. The current runner identifies the failing input or comparison stage without printing the supplied address or commit ID to the log.

| Message | What to check |
| --- | --- |
| Cannot resolve the base or head commit | Check the two full commit IDs and whether the local checkout contains both. Before a first commit, use [the empty base](#before-the-first-commit). |
| Cannot find a common ancestor | Use `fetch-depth: 0` and check that the branches share history. |
| Multiple merge bases | [Inspect the candidate commits](#try-it-on-a-pull-request) and compare an explicit base with the head without `--merge-base`. |
| A Markdown path is not valid UTF-8 | Inspect quoted filenames with `git -c core.quotePath=true ls-files` for the index or `git -c core.quotePath=true ls-tree -r --name-only HEAD` for a commit. Replace `HEAD` with the revision you are checking. |
| Bookmark line fails in the base version | Check that line against the merge base. The list needs local UTF-8 paths and fragments, such as `guide.md#setup`. |
| No Markdown files in the base or proposed version | Check the selected directories or revisions. A file in the editor must be staged to appear in index review. |

#### Write a summary from a shell step

For a shell integration, use a trusted copy of the reviewer alongside the project. With both commits available locally, this shell step writes a Markdown report to a GitHub Actions job summary. Set `REVIEWER` to the trusted tool directory and `BASE_SHA` and `HEAD_SHA` to the pull request commit IDs. Run from the project checkout.

~~~sh
python3 -E -s "$REVIEWER/review_git.py" --merge-base "$BASE_SHA" "$HEAD_SHA" \
  --format markdown --fail-on new >> "$GITHUB_STEP_SUMMARY"
~~~

A broken link introduced by the change fails this step. A link that still works but may point to different instructions appears with a suggested anchor for human review. Keep the reviewer outside the proposed changes and use read-only repository access.

Both review commands support the same exit policies. Try a local preview with `python review_docs.py before/ after/ --format markdown --fail-on never`.

| Option | When the reviewer exits with 1 |
| --- | --- |
| `--fail-on all` (default) | New problems or possible section moves |
| `--fail-on new` | New problems only |
| `--fail-on never` | Never, for an advisory report |

Invalid input still exits with 2. The policy leaves the findings unchanged. Markdown shows the first 50 entries per group, shortens lines over 500 characters and escapes backticks and control characters. Use `--format json` for the complete data.

### What happened on real changes?

[Three merged README fixes](research/PULL_REQUESTS.md) cleared five warnings in our local replay. Reversing them brought all five warnings back. We tested individual files from public pull requests. The test does not establish adoption by those projects.

If you try it on your own change, [report a result](https://github.com/DioExodus99/codex-oss-starter/issues/new?template=review-feedback.md). A missed link or an annoying warning is especially useful. Please use public or invented examples and omit private paths and credentials.

## Use in an automated check

~~~sh
python check_links.py . --format json --fail-empty
~~~

The JSON format writes one object to standard output. The example below shows a project with one broken image. A scan with no Markdown files fails only if you pass `--fail-empty`. Invalid arguments still return status 2 and write usage information to standard error.

~~~json
{
  "schema_version": 1,
  "files": 2,
  "problems": 1,
  "findings": [
    {"source": "docs/guide.md", "line": 2, "reason": "missing", "target": "fig.png"}
  ]
}
~~~

Text reports keep each finding on one line. For example, a file named `notes` followed by a newline and `draft.md` appears as `notes\ndraft.md`. A literal backslash followed by `n` appears as `notes\\ndraft.md`. To test the same distinction in a link, put `[Draft](notes&#10;draft.md)` on a page. Run `python check_links.py .` to see the escaped target and `python check_links.py . --format json` to recover the original value after JSON decoding.

If a terminal or output pipe cannot display a character, text and Markdown reports use backslash escapes for unsupported characters. For example, `東京` can appear as `\u6771\u4eac` in an ASCII-only log. Use `python -X utf8 review_docs.py before/ after/ --format markdown` to request UTF-8 with Python's default I/O settings. To recover exact file names and anchors in an integration, parse `--format json`.

Paths are relative to the scanned directory, using forward slashes. Lines start at one. File and folder errors have null line and target fields. The count includes Markdown files with invalid UTF-8. The report contains original link destinations, so review it before posting it publicly.

## Check only section links

Run `python demo.py --anchors` from the project folder or `python docs.pyz demo --anchors` with a freshly built bundle. Watch three links break when a heading changes. Fixing both README links still leaves one in `SECURITY.md`. The [walkthrough](examples/README.md) uses temporary files and needs no Git.

Already have a file checker? Run `python check_links.py . --anchors-only --fail-empty` to report missing and ambiguous section names in existing Markdown files. This also works with a partial copy of a documentation folder. It keeps read errors visible. It counts missing files, files used as directories, invalid paths, symlink paths and links outside the scanned folder separately as omitted path warnings. They do not affect the exit code in this mode. In JSON, see `omitted_path_warnings`.

A link to an absent Markdown page cannot be checked for a section. Run `--anchors` on the complete repository to include file warnings. Choose one mode per run.

### Check percent-encoded links

Save this example as `guide.md` in an empty folder. Run `python check_links.py path/to/folder --anchors` from the tool directory.

~~~md
# Café

[Correct](#caf%C3%A9)
[Wrong encoding](#caf%E9)
~~~

The first link uses UTF-8. The second produces `invalid fragment` on line 4. Copy the rendered heading ID or use the UTF-8 spelling above. Both `--anchors` and `--anchors-only` check fragments on existing Markdown pages. A missing file still gets a path warning first.

Paths and fragments reject invalid UTF-8 byte sequences and NUL (`%00`). An invalid path produces `invalid path` even without anchor checks. A file backlink search still finds a link with a valid path and a malformed fragment. A section search cannot match that fragment. An invalid search address exits with 2.

## Find links to renamed headings

Run `python check_links.py . --anchors` to check destinations such as [the contribution section](#contribute) or [the audit instructions](research/SPEC.md#reproduce-the-snapshots). Combine it with `--format json` for a structured report. A link to an existing file with an unknown heading produces a `missing anchor` finding.

This optional check approximates [GitHub's heading rules](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax#section-links). It recognizes common Markdown headings, numbered duplicates and explicit HTML anchor names or IDs on anchor tags. Unusual punctuation, nested formatting, nonstandard HTML, generated content and differences between renderers can affect results. It checks only Markdown fragment targets. A valid anchor can still point at the wrong section if headings were reordered.

Closing hashes need a space or tab before them. In `## C# ###`, the title is `C#`. In `## ###`, the title is empty. The checker scans from the end so long runs of padding in generated headings are cheap to skip.

Try this in a POSIX shell from the checkout. Both links should pass. The second heading shares the first heading's ID before duplicate numbering, so its link uses `#c-1`.

~~~sh
docs=$(mktemp -d)
printf '[First](#c) [Second](#c-1)\n\n## C# ###\n## C#%8192s\n' '' > "$docs/guide.md"
python check_links.py "$docs" --anchors --fail-empty
~~~

For an underlined heading in a list or quote, keep the underline inside the same item or quote. Save this as `guide.md` in an empty folder and run `python check_links.py path/to/folder --anchors` from the checkout.

~~~md
[Install](#install) · [Reminder](#reminder)

10. Install
    -------

> Reminder
----------
~~~

The four spaces under `Install` line up with the text after `10.`, so that link passes. The divider below the quote sits outside it. Only `#reminder` reports a missing anchor. Change the last line to `> ----------` and both links pass.

When a heading contains a link, its visible label contributes to the heading ID. Save this as `guide.md` in an empty folder and run `python check_links.py path/to/folder --anchors`.

~~~md
[Server](#setup) and [Client](#setup-1)

## [Setup][install]
Start the server.

## [Setup](guide.md "Read (client) instructions")
Connect the client.

[install]: guide.md
~~~

Both headings display “Setup”, so the second gets `#setup-1`. The checker still checks each link destination. Change the last line to `[install]: gone.md` to see a missing file on the first heading’s line. An undefined reference stays literal.

Query parameters in a heading can look like HTML entities. In this example, `&copy=1` contributes the word `copy` to the ID. The complete entity `&copy;` renders as ©. Save this as `api.md` in an empty folder and run `python check_links.py path/to/folder --anchors`. Both links should pass.

~~~md
[Copy](#search-qbluecopy1) and [Exclude](#search-qbluenot1)

## Search ?q=blue&copy=1

## Search ?q=blue&not=1
~~~

The same rule protects filenames. A Markdown link to `a&notebook;.md` keeps its literal spelling because `&notebook;` is not a named entity. Raw HTML uses its own parsing rules.

For API guides, the checker preserves underscores inside code spans, escaped underscores and the middle of identifiers. It removes paired emphasis around a name. Save this as `api.md` in an empty folder and run `python check_links.py path/to/folder --anchors`. All five links should pass. Change `#user_id` to `#__user_id__` to see a missing anchor.

~~~md
[Widget](#using-widget) and [constructor](#__init__)

## Using `<Widget>`

## `__init__`

## \_\_init\_\_

## __user_id__

## **user_id**

[Escaped](#__init__-1) · [Field](#user_id) · [Same field](#user_id-1)
~~~

The checker leaves complete inline HTML comments out of heading IDs and repair previews. In this example, the editor note stays in the source. Both links pass with `--anchors`. Swap the sections and the reviewer can still follow the server instructions to `#setup-1`.

~~~md
[Server](#setup) and [Client](#setup-1)

## Setup<!-- omit in toc -->
Start the server.

## Setup
Connect the client.
~~~

Comment syntax inside backticks stays literal. Renderers can differ on spaces around comments, so check the published heading ID when whitespace matters.

A fragment with more than one recognized destination produces an `ambiguous anchor` finding at each link that uses it. For example, the heading and custom anchor below compete for the same address. Remove the extra marker or give it a distinct name and update its links.

~~~md
# Server

<a name="server"></a>

[Read](#server)
~~~

Two plain headings called Server get separate generated names. An identical `name` and `id` on the same anchor tag count as one location. The checker skips unused names and ignores code samples. Host-specific HTML handling can change how a browser resolves these links.

If a template repeats an attribute on one `<a>` tag, the checker uses the first `id` and the first `name`, even if empty. Try this in `guide.md` in an empty folder and run `python check_links.py path/to/folder --anchors` from the checkout.

~~~md
## Setup

<a id="current" id="setup" name="legacy" name="old"></a>

[Start](#setup) [Previous](#old)
~~~

Only `#old` is missing. The second `id` adds no competing destination for `#setup`. Remove the repeated attributes and put `<a id="old"></a>` on a separate line to restore the old link.

See [the section rename experiment](research/SECTIONS.md) for a small reproducible example.

## Find valid links that lead to the wrong section

Suppose a guide has two headings called “Setup”, one for a server and one for a client. Reordering them keeps both `#setup` and `#setup-1` valid. Someone following the old server link now reaches the client instructions. To compare two local versions, keep [compare_sections.py](compare_sections.py) beside the checker and run

~~~sh
python compare_sections.py before.md after.md
~~~

The comparison reports a possible move when a unique section body with the same normalized heading reappears at a new anchor and the old anchor still exists. It suggests an anchor to review without rewriting files. By default it skips empty, ambiguous and edited bodies without a marker. See [how to follow small edits](#follow-a-section-through-small-edits). It cannot tell which links people saved. Prefer distinct headings such as “Server setup” and “Client setup”.

If the same title is unavoidable, give each section a unique name on its first nonblank body line in **both** versions. Keep the name with its instructions when moving or editing them.

~~~md
## Setup

<a name="server-setup"></a>
Start the server.

## Setup

<a name="client-setup"></a>
Prepare the client.
~~~

Link directly to `#server-setup`. If older links to `#setup` still exist and the sections swap places, the directory review suggests `#server-setup` even after text edits. It also recognizes an empty `a` element using `id`. Put the tag on its own line with one attribute in single or double quotes. Start the name with an ASCII letter. Additional characters may be ASCII letters, digits, underscores, periods, colons or hyphens. Avoid collisions with any existing IDs. Repeated marker lines or names colliding with generated headings suppress the match. A name left in the wrong section can mislead the review. Check the rendered page on your hosting service.

Use `--format json` for machine-readable output. Exit status is 1 for possible moves, 0 for none and 2 for invalid input. See [the experiment and limits](research/ORDER.md).

## Review a documentation change

With two local snapshots of the same project, run

~~~sh
python review_docs.py before/ after/ --format json
python review_docs.py examples/before examples/after --explain
~~~

The second command runs the included section swap. Expect one possible retarget and exit status 1. The reviewer reuses each verified file path and decoded heading ID when comparing sections. For example, two links to `guide.md?tab=1#%73etup` both refer to `setup`. The report keeps each occurrence, its line number and the original link spelling.

[The review command](review_docs.py) checks headings and file paths in both trees. Moving an old warning to a new line does not make it a new problem. Warnings are matched by source file, reason and link target, counting repeated occurrences. If the source file is renamed or the target is spelled differently, it can count as new. A warning can disappear because a link was removed.

If you add `[New guide](lost.md)` above an existing `[Old notes](lost.md)`, the review reports the **new guide** line. It matches unchanged source lines first, then pairs remaining warnings in reading order. Identical copies can still be indistinguishable. Run `python -m unittest -v test_review.ReviewTests.test_link_added_above_existing_warning_points_to_new_line` to try the example in temporary folders.

**Does a passing review mean every link works?** Compare a folder with itself using `python review_docs.py ../my-project ../my-project --format markdown`. If it contains one broken link, the summary shows `Earlier problems still present: 1.` and zero new problems. The exit code is 0. Text and Markdown summaries show this count only when earlier problems remain. To locate them, run `python check_links.py ../my-project --anchors`.

The reviewer still checks file paths and anchors in both snapshots when a guide stays unchanged. It skips rebuilding the section comparison indexes for identical decoded text. A linked document with invalid UTF-8 is reported as a file problem. The reviewer skips move suggestions that depend on the unreadable document and continues with other guides. A previously reported encoding problem that persists is included in the current problem count.

The command also looks for section moves at anchors that occur in links from the same source file in both versions. It skips moves at unreferenced anchors. It can suggest a replacement for review, but cannot establish the author's intent. Both snapshots must contain Markdown. By default, exit status is 1 for new problems or possible retargets, 0 for neither and 2 for invalid input. Use the regular checker to see all open problems, including old ones.

A page can still contain both `#setup` and `#setup-1` after its author has repaired both links. To recognize a fix, the reviewer matches a unique source line in each version, ignoring the literal destination when it appears once. For example, `[Server](guide.md#setup)` becoming `[Server](guide.md#setup-1)` follows a move if the server instructions also moved to `#setup-1`. A reference use can match by its unchanged source line. When identical lines such as `[Read](guide.md#setup)` occur under distinct headings like Server and Client, the reviewer can use the unchanged heading titles to recognize a repair. For repeated headings, the reviewer can also use the [parent headings of a menu](#which-link-on-the-line-needs-fixing). Repeated labels under one heading and changed surrounding prose can still lead to extra warnings. See [the repeated-label comparison](research/HEADING_REPAIRS.md). See the [repair experiment](research/REPAIRS.md).

### Which link on the line needs fixing?

Suppose two Setup sections swap places in `guide.md`. The original navigation row was `[Server](guide.md#setup) | [Client](guide.md#setup-1)`. You fix the server link, leaving both links pointed at the second heading.

~~~md
[Server](guide.md#setup-1) | [Client](guide.md#setup-1)
~~~

Run `python review_docs.py before/ after/ --explain`. If the row is on line 1 of `index.md`, the warning says `index.md:1 (link 2)` and suggests `#setup`. Update only the client link. The HTML report also shows the link number. In JSON, `link_position` counts from 1 on that line.

To find that link in a shared report, paste `index.md:1 (link 2)` from the terminal or **Share this finding** into **Explore findings**. Search for `index.md:1` to see every finding on the line. To try both searches, run this in a POSIX shell from the repository root, then open `menu.html`. The example leaves both links unrepaired in temporary copies.

~~~sh
python - <<'PY'
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from review_docs import review
from dashboard import render_review

with TemporaryDirectory() as tmp:
    for name in ("before", "after"):
        folder = copytree(Path("examples", name), Path(tmp, name))
        menu = "[Server](guide.md#setup) | [Client](guide.md#setup-1)"
        (folder / "index.md").write_text(menu, encoding="utf-8")
    result = review(Path(tmp, "before"), Path(tmp, "after"), explain=True)
    with open("menu.html", "x", encoding="utf-8") as output:
        output.write(render_review(result))
PY
~~~

A menu can link to several guides. Keep the same labels, order, surrounding text and destination document at each position. Each link needs a distinct label and a verified section. You can mix inline links with references such as `[Server][srv]`, `[Client][]` and `[Home]`. Keep the reference names unchanged and update the URLs in their definitions. The warning points to the link in the menu, even when the definition appears later.

For example, add `# Home` to `manual.md` in both folders and put `[Home](manual.md#home)` before the two links in the original row. After the partial repair, the row looks like this.

~~~md
[Home](manual.md#home) | [Server](guide.md#setup-1) | [Client](guide.md#setup-1)
~~~

The warning now points to link 3. Change the client destination to `guide.md#setup` and rerun the comparison. Both repairs should be recognized.

If the same row layout appears several times, the reviewer can use the nearest heading to tell the rows apart. For example, this menu points to four Setup sections in order.

~~~md
## Server
[Start](guide.md#setup) | [Stop](guide.md#setup-1)
## Client
[Start](guide.md#setup-2) | [Stop](guide.md#setup-3)
~~~

If the two client sections move ahead of the server sections, swap the pairs of addresses. Keep the Server and Client titles unchanged. The reviewer recognizes the repairs even if you also reorder the menu headings. Each matching row must occur only once under its heading. Repeated labels within a row, unverified links, changes of destination document and complex formatting can still leave extra warnings without a link number.

The same rule applies when you add or remove a menu. Suppose the Client menu is deleted and the Server menu is updated to follow the moved instructions.

~~~md
## Server
[Start](guide.md#setup-2) | [Stop](guide.md#setup-3)
~~~

Run `python review_git.py --staged --explain` after staging both files. The repaired row should give no warning. If Stop still uses `#setup-1`, expect a warning for link 2 suggesting `#setup-3`. When a layout repeats in either version, the reviewer needs a unique matching heading on both sides.

If both menus use the same subheading, keep their parent titles too. For example, insert `### Actions` under both `## Server` and `## Client` in the original menu. After the same swap, the repaired menu looks like this.

~~~md
## Server
### Actions
[Start](guide.md#setup-2) | [Stop](guide.md#setup-3)
## Client
### Actions
[Start](guide.md#setup) | [Stop](guide.md#setup-1)
~~~

The reviewer distinguishes Server → Actions from Client → Actions. If the nearest title repeats, the full chain of titles must match in both versions. Each title in that chain must be unique among its siblings after normalization. Two Actions headings under Server can still trigger warnings.

### Check a menu with API names and tooltips

API menus can include labels like `C++` and `build()`, paths with spaces in angle brackets and quoted link titles. Keep the titles and delimiters unchanged. This example uses the bundled guides in a temporary folder. Run it from the checkout in a POSIX shell. The result `2 setup` means the second link still needs `#setup`.

~~~sh
python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from review_docs import review

with TemporaryDirectory() as temp:
    before, after = Path(temp, "before"), Path(temp, "after")
    for folder, first in ((before, "setup"), (after, "setup-1")):
        folder.mkdir()
        guide = Path("examples", folder.name, "guide.md")
        (folder / "API guide.md").write_bytes(guide.read_bytes())
        menu = f'[C++](<API guide.md#{first}> "Server") | [C#](<API guide.md#setup-1> "Client")'
        (folder / "index.md").write_text(menu, encoding="utf-8")
    for item in review(before, after)["possible_retargets"]:
        print(item["link_position"], item["suggested_anchor"])  # 2 setup
PY
~~~

For function names, try this replacement for the `menu =` line. Keep one pair of backticks around each complete name in both versions.

~~~python
        menu = f'[`serve()`](<API guide.md#{first}>) | [`connect()`](<API guide.md#setup-1>)'
~~~

The result `2 setup` points to `connect()`. The reviewer recognizes the repair to `serve()`. Identical visible names, changed formatting and extra code on the line can still leave warnings without positions.

To try the same swap with references, replace the `menu =` line above with these lines and run the example again.

~~~python
        second = "setup-1"
        menu = (f"[Server][srv] | [Client][cli]\n\n[srv]: <API guide.md#{first}>\n"
                f"[cli]: <API guide.md#{second}>")
~~~

The result is still `2 setup`. Change the first replacement line to `second = "setup" if folder == after else "setup-1"`. Both links now follow their original sections and the example prints nothing.

For a menu inside a blockquote or a cited footnote, keep the quote prefix or footnote name unchanged. Only links count toward the position. Insert this line just before `write_text` in the original example to put the menu inside a GitHub alert.

~~~python
        menu = "> [!NOTE]\n> " + menu
~~~

The result is still `2 setup`. To try a footnote instead, replace that line with `menu = "See the instructions[^nav].\n\n[^nav]: " + menu`. Print `item["line"]` alongside the link position to see where to edit. The menu is on line 2 in the alert and line 3 in the footnote.

### Compare your edits with a Git commit

From this project’s root, create a temporary checkout of the last commit beside the working folder. Choose a sibling path that does not already exist. This lets you keep staged and unstaged changes in place.

~~~sh
git worktree add --detach ../docs-before HEAD
python review_docs.py ../docs-before . --format json
~~~

To compare a branch against a different base, replace `HEAD` with the desired commit. The scan includes untracked Markdown files outside ignored directories. Review any findings and keep the comparison checkout unchanged. When you are finished, remove just the temporary worktree.

~~~sh
git worktree remove ../docs-before
~~~

To review another repository, run the two Git commands from that repository and use the full path to this project's `review_docs.py` in the middle command.

## What it checks

The [checker](check_links.py) scans UTF-8 Markdown files ending in .md. It checks inline and reference-style links and images relative to their page. A leading slash starts at the scanned folder. Paths outside that folder are flagged. External URLs are skipped. Heading checks are off by default. No network requests are made. The scan skips symlinked documents, symlinked directories, `.git`, `.venv`, `node_modules` and `__pycache__`.

A trailing slash asks for a directory. Save this example as `guide.md` in an empty folder and run `python check_links.py path/to/folder --anchors` from the checkout.

~~~md
# Setup

[Page](guide.md#setup) [Folder](./) [Typo](guide.md/#setup)
~~~

Only the last link reports `not a directory`. Remove the slash before `#setup`. A final `%2F` or `/.` also requires a directory. This path check works without `--anchors` and applies to tracked assets in staged and committed Git reviews.

The checker reads each paragraph as a unit. Labels, code spans and link titles can cross a line break. A paragraph can continue a quote without repeating its marker, and a nested list can return to its parent indentation. It reports the opening line of each link. A linked image checks both files, with the outer link first. For example, the following markup checks both the guide and its thumbnail.

~~~md
[![Preview](thumb.png)](guide.md)
~~~

There is one trap with badges. Save this as `guide.md` in an empty folder and run `python check_links.py path/to/folder`.

~~~md
[![Build [CI]](badge.svg)](build.md)

[CI]: ci.md
~~~

Only `badge.svg` is missing. The reference inside the image description resolves, so the surrounding link cannot form and `(build.md)` stays literal. The description contributes no clickable link of its own. Remove the definition and the checker also reports `build.md`.

HTML inside a resolved image description contributes no destination. To see this, save the following as `guide.md` beside a file named `thumb.png` and run `python check_links.py path/to/folder --anchors`.

~~~md
![Preview <a id="setup"></a>][thumbnail]

[Start here](#setup)

[thumbnail]: thumb.png
~~~

The checker reports `missing anchor` on line 3. Add a real `## Setup` heading above the image and the warning clears. If an image reference has no definition, its markup can remain visible, so the checker still counts anchors there.

It handles balanced parentheses, common fences and a destination starting on the next line. It recognizes full, collapsed and shortcut references. Labels and definitions can span multiple lines. Underlined headings can precede a definition without a blank line. An empty list marker inside a paragraph does not automatically start a new list. For example, both links below resolve to the same file.

~~~md
[Read the guide][guide] or open [guide][].

[guide]: CONTRIBUTING.md
~~~

In long paragraphs, the checker jumps to Markdown punctuation and keeps the original line numbers. It also skips the extra pass for HTML anchors when a page contains no `<`. Try a long generated paragraph with a code example in the middle and one real link at the end.

~~~sh
python - <<'PY'
from check_links import targets

prose = "Plain text. " * 5000
lines = [prose + "`[example](ignore.md)`", prose + "[Read](guide.md)"]
print(list(targets(lines)))  # [(2, 'guide.md')]
PY
~~~

If a generator leaves a long run of unfinished links on one line, the checker skips repeated scans of bare destinations it already knows cannot close. It still checks complete links inside that text. Try this in the checkout.

~~~sh
python -c "from check_links import targets; print(list(targets(['[draft](' * 1000 + '[Guide](guide.md)'])))"
~~~

The result is `[(1, 'guide.md')]`. This example extracts destinations without checking the filesystem.

When you put a code example after a quoted reference definition, leave a blank line before the example. Without it, an indented quotation can still contain a live link. In this example the checker examines `guide.md`.

~~~md
> [source]: reference.md
    > [Read](guide.md)
~~~

See the [quote experiment](research/QUOTES.md) for boundary cases and the [media control](research/SPEC.md#the-paired-media-result) for the measurement that exposed this behavior.

The first definition wins, including an explicitly empty destination such as `[guide]: <>`. Reports point to each use, so an unused definition produces no warning. The checker buffers one document at a time. It accounts for tabs in indentation and skips fenced examples inside common lists and block quotes. Adjacent top-level HTML blocks share a parse stream. An unclosed tag can hide the next link, while a new list or quote starts a separate block. It also checks local destinations in HTML anchors and images, such as `<img src="thumb.png">`. It also checks each local `srcset` candidate on `img` and `source`, including dark-mode images and high-resolution variants. Both `src` and `srcset` can be checked on the same tag. Markdown-looking text inside HTML attributes does not create a link. Reference lookahead is capped at 32 lines per definition. Complex nesting and arbitrary HTML have limited support. For instance, this reference can put its path on a separate line.

~~~md
See [instructions][guide].

[guide]:
  CONTRIBUTING.md
~~~

A reference title can start below the destination and wrap onto another line. Try this from the checkout in a POSIX shell. The example in the title produces no warning. Remove the closing quote and `example.md` becomes a link on line 4. Starting a new block such as `<div>` also ends the search for a closing quote.

~~~sh
python - <<'PY'
from check_links import targets
text = '''See [instructions][guide].

[guide]: CONTRIBUTING.md
  "Use [label](example.md)
  to link to a file"'''
print(list(targets(text.splitlines())))  # [(1, 'CONTRIBUTING.md')]
PY
~~~

Numbered instructions can also appear in a tooltip. Save the following as `notes.md` in an empty folder and run `python check_links.py path/to/folder`.

~~~md
[Read][steps]

[steps]: guide.md "1. Read [example](example.md)
  2. Open the app"
~~~

Expect one missing file on line 1, `guide.md`. The second step continues the title, so `example.md` is just text. Change `2.` to `1.` and the list interrupts the title. The example link on line 3 now needs checking.

### Quoted examples in lists

Save this as `notes.md` in an empty folder. Run `python check_links.py path/to/folder --anchors` from the checker folder.

~~~md
- > ```md
  > [Example](sample.md)
  > ```
  > [Read the guide](guide.md)
~~~

Expect one missing file on line 4, `guide.md`. The quoted code on line 2 is an example. Keep the `>` markers aligned under the first one. If you stage this page, `python review_git.py --repo path/to/project --staged` checks the same live link.

### Links in task lists

A checked box can look like a shortcut reference. Save this as `tasks.md` in an empty folder and run `python check_links.py path/to/folder`.

~~~md
- [x] Run the tests
- [X] Read [the checklist][x]
- [ ] Review [x]

[x]: checklist.md
~~~

Expect two missing links to `checklist.md` on lines 2 and 3. The checkboxes themselves add no warnings. A marker must follow the list bullet or number, with a space or tab before any following text. `- [x](guide.md)` remains a link. Start a numbered list at 1 or leave a blank line after introductory prose. When comparing menus in task lists, keep the checkbox state unchanged so the reviewer can match the two rows.

### Links in footnotes

Save this as `notes.md` in an empty folder and run `python check_links.py path/to/folder --anchors` from the checkout.

~~~md
See the source[^manual] and the review status[^status].

[^manual]: [Read the guide](guide.md#setup)
[^status]: verified
[^draft]: [Unused draft](draft.md)
~~~

Expect one missing file on line 3, `guide.md#setup`. The checker treats `verified` as prose and skips the unused draft. Repeating a citation checks its definition once. Use ordinary top-level `[^name]:` notes, indent continuation paragraphs by four spaces and leave a blank line before ordinary link definitions. Nested footnotes and renderer-generated footnote IDs are outside this check.

### Links through symbolic links

If `latest` is a symlink to `version-2`, a link to `latest/guide.md#setup` now produces a `symlink path` warning. The checker stops at the symlink even if its target is inside the project. Link directly to `version-2/guide.md#setup` to check that heading. The same rule applies to symlinks to individual files. With `--anchors-only`, these destinations count as omitted path warnings. Git reviews omit symlinks from their snapshots, so they can appear as missing paths there.

### Spaces in HTML link and image URLs

Raw HTML URLs can have spaces inside the quotes. The checker ignores surrounding ASCII whitespace for lookup and keeps the original attribute value in findings and backlinks. Interior spaces, `%20` and nonbreaking spaces still count. This rule leaves Markdown destinations and HTML anchor IDs unchanged.

Try this from the checkout in a POSIX shell. Both the image and the heading should resolve. The backlink points to line 3. Replace `#setup ` with `#setup%20` to try a different heading ID and see a missing anchor.

~~~sh
docs=$(mktemp -d)
touch "$docs/start here.png"
printf '%s\n' '# Setup' '' '<a href=" #setup ">Start</a>' '<img src=" start here.png ">' > "$docs/index.md"
python check_links.py "$docs" --anchors --backlinks 'index.md#setup'
~~~

### Ampersands in HTML URLs

In an HTML image tag, `src="photo&notebook.png"` and `src="photo&amp;notebook.png"` both point to the file `photo&notebook.png`. The checker keeps the literal ampersand in `&notebook` and in query parameters such as `&copy=1`. It still decodes complete references like `&copy;` to ©. This also applies to HTML anchor IDs and responsive image paths.

Try this in a POSIX shell from the checkout. Both images should pass and the backlink on line 3 should keep `&copy=1`. Rename the image file and run the check again to see both missing paths.

~~~sh
docs=$(mktemp -d)
touch "$docs/photo&notebook.png"
printf '%s\n' '<img src="photo&notebook.png">' '<img src="photo&amp;notebook.png">' \
  '<a href="index.md?lang=en&copy=1">Read</a>' > "$docs/index.md"
python check_links.py "$docs" --backlinks index.md
~~~

### Check responsive images

~~~html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="dark.svg">
  <img src="diagram.png" srcset="diagram.png 1x, diagram@2x.png 2x" alt="Diagram">
</picture>
~~~

Run `python check_links.py .` to check local candidates and fallback paths. Each occurrence counts separately. A missing image is reported at the opening line of its tag. The checker does not validate image contents, viewport settings or descriptor syntax. See [the picture tests](research/PICTURES.md).

### Will screenshots still load at a directory URL?

Suppose `guide.md` contains `<img src="images/start.png">`. The file exists beside the guide in `images/`. When a site serves the page at `/guide/` and keeps the HTML unchanged, the browser requests `/guide/images/start.png`. This can leave a blank screenshot even when the source check passes.

Try the difference in a POSIX shell from a current checkout. The placeholder file tests the path only.

~~~sh
docs=$(mktemp -d)
mkdir "$docs/images"
touch "$docs/images/start.png"
printf '%s\n' '<img src="images/start.png">' > "$docs/guide.md"
python check_links.py "$docs"
python check_links.py "$docs" --directory-urls
~~~

Expect zero problems, then one warning on line 1 with `check guide/images/start.png` and exit code 1. Check the built page. If the generator rewrites Markdown images, try `![Start](images/start.png)` and rebuild. Another option is to publish `guide.html` beside the images folder.

Run `python check_links.py docs --directory-urls --anchors --format json` against your documentation source. The extra warnings include `site_path`. Ordinary missing files appear once. Backlinks still refer to source files. Use `--anchors-only` separately.

This optional simulation assumes assets keep their paths and treats `index.md` and `README.md` as folder landing pages. It checks relative HTML `img src` and `img` or `source` entries in `srcset`. It skips Markdown images, root-relative paths and external URLs for the extra check. It runs offline without reading build configuration or running site plugins. Custom routes, generated assets and rewritten HTML can change the result.

## Why the order of characters matters

~~~md
[guide](manual.md)`x`
[guide]`x`(manual.md)
~~~

Only the first line should trigger a file check. The old checker reported both. See [the paired experiment and its limits](research/README.md) for the fix, 2,097,152 generated cases and a follow-up that fixed all 227 reference-style failures in that test.

An escaped backtick can sit right against the start of inline code. The first backtick below is literal and the second starts the example. Run this from the checkout in a POSIX shell to see which link gets checked.

~~~sh
python - <<'PY'
from check_links import targets
line = r"Write \``[example](sample.md)` then [real](guide.md) and `code`"
print(list(targets([line])))  # [(1, 'guide.md')]
PY
~~~

The [CommonMark audit](research/SPEC.md) compares the local destinations with those in 652 published examples. The [context tests](research/INTERACTIONS.md) combine adjacent fragments to look for failures that individual examples miss.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [test cases](test_links.py). When reporting a parsing issue, include the shortest Markdown example that reproduces it and the destinations you expected.

[MIT license](LICENSE). This independent project has no official affiliation with OpenAI.
