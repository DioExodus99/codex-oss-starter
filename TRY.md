# Would this catch a broken link in your documentation?

Try one folder with one Python file. The checker runs offline, reads Markdown and prints its findings locally. It does not edit your documents or send results anywhere. It is free to use and adapt under the [MIT license](LICENSE). You do not need a Codex subscription or API key.

**See the problem in two clicks.** Open the server instructions [before](examples/before/guide.md#setup) and [after](examples/after/guide.md#setup). The address still ends in `#setup`. The second link now opens the client instructions. [Here is where the server section went](examples/after/guide.md#setup-1).

## Check one folder

[Save check_links.py](https://raw.githubusercontent.com/DioExodus99/codex-oss-starter/be9172cddd11460d407fef50896564267dd98bb2/check_links.py) in a new folder or [inspect the pinned source](https://github.com/DioExodus99/codex-oss-starter/blob/be9172cddd11460d407fef50896564267dd98bb2/check_links.py) first. Use Python 3.10 or newer. Replace the path with your own. On Windows, use `py` in place of `python3`.

~~~sh
python3 check_links.py "../my-project" --anchors --fail-empty
~~~

This checks files and headings as they are now. The single file has SHA-256 `4c88fc8b713106543279318681d5a81e7de25b9e4b9020dd337ecb7c6fcac729`.

## Try the full reviewer

To catch a working link that changed meaning, compare two versions. [Download the tested ZIP](https://github.com/DioExodus99/codex-oss-starter/archive/be9172cddd11460d407fef50896564267dd98bb2.zip), extract it and run these commands in the folder containing `build_tool.py`.

~~~sh
python3 build_tool.py docs.pyz
python3 docs.pyz review examples/before examples/after --explain --format markdown --fail-on never
python3 docs.pyz dashboard --demo --output sample.html
~~~

The builder should print SHA-256 `3ae774e6414924be67702ed3ab2ceb94e51b0ecdb4aa0b7641540748c55c9038` for `docs.pyz`. Use fresh output names. The comparison reports **zero new problems and one possible section move**. Look for `index.md:3` and `review #setup-1`. The last command creates a separate [shareable demo](README.md#share-a-demo-without-sharing-your-files) using invented documents.

**Ready to try one pull request?** [Copy the advisory workflow](examples/review-advisory.yml) or [preview it locally](README.md#review-a-pull-request-in-ci). The workflow reports new problems and possible moves in the run summary. Findings do not fail the job. Setup errors still do. [Tell us about a warning](#tell-us-what-happened) that helped or got in your way.

---

The earlier downloads below keep their original checksums and behavior. Use the versions above for the latest examples on this page.

## Find links before changing a heading

[Save the Backlinks version of check_links.py](https://raw.githubusercontent.com/DioExodus99/codex-oss-starter/2d0b47d1f2864191607621a41e2c5cf47b80a7cb/check_links.py) in a new folder. This standalone version includes the basic checks below. Use Python 3.10 or later. Replace the folder and headings with your own.

**Windows PowerShell**

~~~powershell
py check_links.py "C:\projects\my-project" --backlinks "README.md#install" --backlinks "README.md#first-installation"
~~~

**macOS or Linux**

~~~sh
python3 check_links.py "$HOME/projects/my-project" --backlinks "README.md#install" --backlinks "README.md#first-installation"
~~~

Each match shows a source file, line number and link destination. To [block retired links in CI](README.md#check-a-migration-before-merging), watch only addresses you intend to remove.

[Inspect this version](https://github.com/DioExodus99/codex-oss-starter/blob/2d0b47d1f2864191607621a41e2c5cf47b80a7cb/check_links.py). Its SHA-256 digest is `3d3d5e272fb2f10aea5e9d59aedb1c8861cd77847ac1dc7338d155f852c45a4a`.

## Try it on your project

1. [Inspect check_links.py on GitHub](https://github.com/DioExodus99/codex-oss-starter/blob/7937c4a24a85e3027fb9fd2dee1a0eb00fd9ef9f/check_links.py) or [save the source file](https://raw.githubusercontent.com/DioExodus99/codex-oss-starter/7937c4a24a85e3027fb9fd2dee1a0eb00fd9ef9f/check_links.py). Keep the name `check_links.py`.
2. Open a terminal in the folder where you saved it. Use Python 3.10 or later. No packages to install.
3. Replace the sample folder with the path to your local project. Start with section links if your team already checks filenames.

**Windows PowerShell**

~~~powershell
py check_links.py "C:\projects\my-project" --anchors-only --fail-empty
~~~

**macOS or Linux**

~~~sh
python3 check_links.py "$HOME/projects/my-project" --anchors-only --fail-empty
~~~

A warning identifies the source document, line and the destination that needs attention. For example, if a page called `forms.md` still exists but its heading changed from “Required State” to “Mandatory State”, you might see this warning.

~~~text
guide.md:1: missing anchor: forms.md#required-state
~~~

Look at the rendered page before you edit anything. Different sites can generate different names for a heading. To check missing files too, replace `--anchors-only` with `--anchors`. Otherwise, warnings about missing or invalid paths are counted separately and excluded from the exit status. An omitted file cannot be checked for headings.

Exit 0 means no findings in the selected mode. Exit 1 flags findings or an empty scan with `--fail-empty`. Exit 2 means the command could not run. For automation, add `--format json`.

## Try a section move without installing anything

Open [the original Setup link](examples/before/guide.md#setup) and [the revised Setup link](examples/after/guide.md#setup). Both headings exist. The second link takes a reader looking for the server to the client. [The server instructions moved here](examples/after/guide.md#setup-1).

## Run the portable reviewer

[Download the tested source ZIP](https://github.com/DioExodus99/codex-oss-starter/archive/7937c4a24a85e3027fb9fd2dee1a0eb00fd9ef9f.zip) and extract it. Open a terminal inside the extracted folder containing `build_tool.py`. These commands create one file named `docs.pyz` and run two examples. A second build requires a fresh output name.

**Windows PowerShell**

~~~powershell
py build_tool.py
py docs.pyz demo
py docs.pyz review examples/original examples/edited --follow-edits --fail-on new
Get-FileHash docs.pyz -Algorithm SHA256
~~~

**macOS or Linux**

~~~sh
python3 build_tool.py
python3 docs.pyz demo
python3 docs.pyz review examples/original examples/edited --follow-edits --fail-on new
python3 -c "import hashlib, pathlib; print(hashlib.sha256(pathlib.Path('docs.pyz').read_bytes()).hexdigest())"
~~~

The demo verifies a repair in temporary files. In the second example, the server section moved and one line changed. Expect zero new problems and one possible move. The reviewer uses two unchanged lines to suggest `#setup-1`. The advisory setting keeps this example at exit 0.

The SHA-256 digest of `docs.pyz` built from the tested ZIP is `ae3555bd918cb8ac6d380daf672f3572c18a3853bbeb906aaf5ce40d0952bab1`. This digest checks the build for that revision only. The archive contains the tools and license. Use the original source folder for the sample guides.

To check a working repository, copy `docs.pyz` to a convenient location and run `python3 docs.pyz check ../my-project --anchors --fail-empty` with your own path. This older build includes six of the [portable commands](README.md#carry-the-reviewer-as-one-file). It predates `dashboard` and `diagnose`. Git history commands require a Git checkout with both revisions available locally.

Before committing, try `python3 docs.pyz git --repo ../my-project --staged --explain --fail-on new` (use `py` in PowerShell). This compares what you staged with the last commit. A fix you saved but have yet to stage will be absent from the report. For automated reviews, see the [example pull request workflow](examples/review-workflow.yml).

## Check an address someone saved

Try `python3 docs.pyz review examples/before examples/after --bookmarks examples/bookmarks.txt --explain --fail-on new` from the extracted folder. On Windows, start with `py`. This example checks a client bookmark alongside the project's server link. Both URLs still resolve. Each one now leads to the other topic. See [how to provide your own list](README.md#check-readers-saved-bookmarks).

## Tell us what happened

[Share feedback on GitHub](https://github.com/DioExodus99/codex-oss-starter/issues/new?template=review-feedback.md). One example is enough. What did you expect, what happened and would you keep the check enabled? A false warning or a missed problem is especially useful. Please use made-up filenames if the project is private. GitHub issues are public.

The original single-file and portable downloads below the Backlinks example are pinned to commit `7937c4a24a85`. The SHA-256 digest of the original single-file download is `9f922e5bb13d85b477bdad02d34754a5bf4b95f0ab13ce6a6268aaad2d7f81f3`.
