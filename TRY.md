# Would this catch a broken link in your documentation?

Try one folder with one Python file. The checker runs offline, reads Markdown and prints its findings locally. It does not edit your documents or send results anywhere. It is free to use and adapt under the [MIT license](LICENSE). You do not need a Codex subscription or API key.

You can also [see an example on GitHub](#try-a-section-move-without-installing-anything) or [build the full reviewer](#run-the-portable-reviewer).

## Try it on your project

1. [Inspect check_links.py on GitHub](https://github.com/DioExodus99/codex-oss-starter/blob/4fd313a4bd4be57af0e723455e201edb5448bf92/check_links.py) or [save the source file](https://raw.githubusercontent.com/DioExodus99/codex-oss-starter/4fd313a4bd4be57af0e723455e201edb5448bf92/check_links.py). Keep the name `check_links.py`.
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

[Download the tested source ZIP](https://github.com/DioExodus99/codex-oss-starter/archive/4fd313a4bd4be57af0e723455e201edb5448bf92.zip) and extract it. Open a terminal inside the extracted folder containing `build_tool.py`. These commands create one file named `docs.pyz` and run two examples. A second build requires a fresh output name.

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

The SHA-256 digest of `docs.pyz` built from the tested ZIP is `36517d3101fc7a51e5d4e4615e66a9343e90d05f26d4d73fa284c2175c7fee17`. This digest checks the build for that revision only. The archive contains the tools and license. Use the original source folder for the sample guides.

To check a working repository, copy `docs.pyz` to a convenient location and run `python3 docs.pyz check ../my-project --anchors --fail-empty` with your own path. See [all six commands](README.md#carry-the-reviewer-as-one-file) and [the Git instructions](README.md#try-it-on-a-pull-request). Git history commands require a Git checkout with both revisions available locally.

## Tell us what happened

[Share feedback on GitHub](https://github.com/DioExodus99/codex-oss-starter/issues/new?template=review-feedback.md). One example is enough. What did you expect, what happened and would you keep the check enabled? A false warning or a missed problem is especially useful. Please use made-up filenames if the project is private. GitHub issues are public.

For reproducibility, this guide pins the download to commit `4fd313a4bd4b`. The SHA-256 digest of the single-file download is `466167eb6e2a0daefd3255b0ae364f0386d72f64b18d0558b6c952831b0e5e25`.
