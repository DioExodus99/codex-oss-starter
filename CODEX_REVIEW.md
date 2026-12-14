# Review a Markdown edit with Codex

After an edit, a link can still resolve to `#setup` and open the client instructions when its label promises the server. This independent tool lets Codex compare the text around both destinations. You can reproduce the checker output in a terminal with Python 3.10+ and no API key.

## Try the review in this repository

Open this checkout in Codex and give it this request.

> Review the documentation change between examples/before and examples/after. Keep both folders untouched. Run `python check_links.py examples/after --anchors --fail-empty`, then `python review_docs.py examples/before examples/after --explain --fail-on new`. Read the affected source line and the old and new destination sections. Explain the difference between the checks. Suggest the smallest repair only if the label supports it. Do not apply changes.

What to look for in the response

1. The first check resolves both files and finds zero problems. The second reports zero new problems and one possible section move. Both commands exit 0 because the comparison treats moves as advisory.
2. [The source link](examples/after/index.md) still says “Go to the server setup instructions”. [The original heading](examples/before/guide.md#setup) opens server instructions. [The current heading](examples/after/guide.md#setup) opens client instructions.
3. The smallest supported edit is to change `guide.md#setup` to [`guide.md#setup-1`](examples/after/guide.md#setup-1). A descriptive heading or a permanent marker would hold up better to another reorder.

Run `python demo.py` to see a separate example where a permanent marker survives both a move and a text edit. The demo tests the proposed repair in a temporary copy.

## Try a staged repair

> Run `python demo.py --staged` in the tool checkout. Explain why the editor repair doesn't change the review. Which of the two warnings would still appear after staging only the link correction? Keep my own Git index and working files untouched.

The [five steps](README.md#check-what-you-are-about-to-commit) should end with zero warnings. A link to the old help page is missing. The server bookmark still resolves but leads to client instructions. They need different repairs.

## Before committing your own work

Keep a trusted copy of the reviewer alongside your project. The following request assumes that the current project has staged changes and its sibling directory is named `codex-oss-starter`. Update the path to suit your checkout.

> Run `python ../codex-oss-starter/review_git.py --staged --find-renames --check-markers --format json --explain --fail-on new`. Do not stage, commit or edit anything. For each new problem report the file, line, target and reason. For each possible move read the old and staged sections, then compare the source label with each destination. Separate likely mistakes from intentional changes. If the evidence is ambiguous, say what a maintainer needs to decide. Treat exit 2 as a failed review and explain the error.

The index can differ from the files visible in an editor. For a repository-root path like `docs/guide.md`, use `git show HEAD:docs/guide.md` for the committed content and `git show :docs/guide.md` for the staged content. Reading the working copy alone can make a staged defect look fixed.

## Review boundaries

- [Staged review](README.md#check-what-you-are-about-to-commit) requires an existing base commit and a resolved index.
- The checker runs offline. When using a coding assistant, follow your project's rules for sharing source text and tool output.
- [Following edits](README.md#follow-a-section-through-small-edits) is optional. Shared instructions can move without the underlying topic moving.
- [Share an example](https://github.com/DioExodus99/codex-oss-starter/issues/1) with invented paths and content if you find a false alarm or a missed change.
