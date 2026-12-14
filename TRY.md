# Would this catch a broken link in your documentation?

Try one folder with one Python file. The checker runs offline, reads Markdown and prints its findings locally. It does not edit your documents or send results anywhere. It is free to use and adapt under the [MIT license](LICENSE). You do not need a Codex subscription or API key.

## Try it on your project

1. [Inspect check_links.py on GitHub](https://github.com/DioExodus99/codex-oss-starter/blob/d2df5d79599d0ac7ef71433a7c92984ba7aa64a6/check_links.py) or [save the source file](https://raw.githubusercontent.com/DioExodus99/codex-oss-starter/d2df5d79599d0ac7ef71433a7c92984ba7aa64a6/check_links.py). Keep the name `check_links.py`.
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

## Try a safe example instead

[Download the project ZIP](https://github.com/DioExodus99/codex-oss-starter/archive/d2df5d79599d0ac7ef71433a7c92984ba7aa64a6.zip), extract it and run `python3 demo.py` or `py demo.py` inside the extracted project folder. This example creates disposable guides. It shows how a working link can take you to the wrong section, then verifies a repair. For reviewing two local commits see [the Git instructions](README.md#try-it-on-a-pull-request).

## Tell us what happened

[Share feedback on GitHub](https://github.com/DioExodus99/codex-oss-starter/issues/new?template=review-feedback.md). One example is enough. What did you expect, what happened and would you keep the check enabled? A false warning or a missed problem is especially useful. Please use made-up filenames if the project is private. GitHub issues are public.

For reproducibility, this guide pins the download to commit `d2df5d79599d`. The SHA-256 digest of the single-file download is `466167eb6e2a0daefd3255b0ae364f0386d72f64b18d0558b6c952831b0e5e25`.
