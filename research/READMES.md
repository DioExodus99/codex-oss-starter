# Compare frozen versions on public project READMEs

The initial [three documents](README.md) came from one owner. For a broader check we selected eight Markdown parsers, eight documentation projects and eight command-line projects. We fixed the checker at commit `74b062b9` and saved [the input manifest](readmes.json) before scoring. No project in the collection is maintained by this repository's owner.

We obtained 22 Markdown READMEs. The Docusaurus snapshot was unavailable during collection. Pip uses reStructuredText for its README. Neither missing input is scored. The manifest records these exclusions and identifies each included document by repository, revision, path and SHA-256. We retain no copies of the input documents in this project.

## What a match means

[The script](readme_test.py) compares local destination paths, preserving multiplicity. It excludes external URLs and fragment-only references. It decodes percent escapes and ignores queries and fragments. It counts HTML anchor destinations and image sources, and includes embedded resources in renderer output following the [media experiment](SPEC.md#the-paired-media-result). The original and frozen checkers extract paths directly from Markdown. The two reference engines are markdown-it-py 3.0.0 and Pandoc 3.1.11.1 in CommonMark mode.

Each checker is compared separately with both engines. An exact match requires equal path multisets. Documents with no local destinations in either renderer are counted separately from positive documents. We do not check file existence, hosting behavior or whether any project would adopt this tool.

The collection is a convenience sample. A common result across tools may still be incorrect. Both renderer outputs use the same HTML path extractor. These measurements describe this snapshot only.
