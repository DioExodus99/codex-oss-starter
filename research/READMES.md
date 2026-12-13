# Compare frozen versions on public project READMEs

The initial [three documents](README.md) came from one owner. For a broader check we selected eight Markdown parsers, eight documentation projects and eight command-line projects. We fixed the checker at commit `74b062b9` and saved [the input manifest](readmes.json) before scoring. No project in the collection is maintained by this repository's owner.

We obtained 22 Markdown READMEs. The Docusaurus snapshot was unavailable during collection. Pip uses reStructuredText for its README. Neither missing input is scored. The manifest records these exclusions and identifies each included document by repository, revision, path and SHA-256. We retain no copies of the input documents in this project.

## What a match means

[The script](readme_test.py) compares local destination paths, preserving multiplicity. It excludes external URLs and fragment-only references. It decodes percent escapes and ignores queries and fragments. It counts HTML anchor destinations and image sources, and includes embedded resources in renderer output following the [media experiment](SPEC.md#the-paired-media-result). The original and frozen checkers extract paths directly from Markdown. The two reference engines are markdown-it-py 3.0.0 and Pandoc 3.1.11.1 in CommonMark mode.

Each checker is compared separately with both engines. An exact match requires equal path multisets. Documents with no local destinations in either renderer are counted separately from positive documents. We do not check file existence, hosting behavior or whether any project would adopt this tool.

The collection is a convenience sample. A common result across tools may still be incorrect. Both renderer outputs use the same HTML path extractor. These measurements describe this snapshot only.

## Results

[Per-project counts and hashes](readme-results.json) show that 15 documents had at least one local path and seven had none. Both reference engines agreed on all 22 inventories. The checker was frozen before scoring, and we kept every readable Markdown document in the manifest.

| Measure | Starting checker | Frozen checker |
| --- | ---: | ---: |
| Exact documents out of 22 | 17 | 22 |
| Exact among 15 positive documents | 10 | 15 |
| Matched local path occurrences out of 79 | 68 | 79 |
| Extra path occurrences | 0 | 0 |

Looking at the 11 newly detected occurrences explains the improvement. The older checker skipped seven HTML attributes, three Markdown links in a nested list and one wrapped link. These are destinations that need checking. The experiment provides no evidence that the files are broken.

| Input at the pinned revision | Additional occurrences | Source of the difference |
| --- | ---: | --- |
| [Mistune](https://github.com/lepture/mistune/blob/f7ec702edfc1ad5579a76f881238841af266d93c/README.md#L5) | 1 | Logo in an HTML image |
| [Showdown](https://github.com/showdownjs/showdown/blob/d1a8d16344b855ea2f37677ee8a9e0cc2c597ea4/README.md#L474) | 3 | Indented list item with build output paths |
| [Docsify](https://github.com/docsifyjs/docsify/blob/ab59728a896b656a4a23c15b5b5d1c5c882a4ded/README.md#L3) | 1 | Icon in an HTML image |
| [bat](https://github.com/sharkdp/bat/blob/696d60bf7920ee35a99b5dff685abbbbcfa24e86/README.md#L2-L20) | 5 | HTML logo and four links to translations |
| [ripgrep](https://github.com/BurntSushi/ripgrep/blob/3e85c6c148fdce38a99ceeb9d2780dc7b03b4a4f/README.md#L123-L124) | 1 | Link label split across two lines |

The figures count occurrences. Several links to different sections of one guide can contribute multiple occurrences of a single local path. A checker that deduplicates before comparison would hide the missing ripgrep occurrence.

## Reproduce

Use a full clone and Python 3.13. Install markdown-it-py 3.0.0 and Pandoc 3.1.11.1 with Lua support separately. This optional preparation step downloads only the pinned Markdown files from GitHub into a temporary folder. The measurement itself is offline.

~~~sh
work=$(mktemp -d)
mkdir "$work/docs" "$work/research"
python - "$work/docs" <<'PY'
import hashlib, json, pathlib, re, sys, urllib.request
root = pathlib.Path(sys.argv[1])
for row in json.loads(pathlib.Path("research/readmes.json").read_text(encoding="utf-8")):
    if "status" in row:
        continue
    repo, ref, path = row["repo"], row["ref"], row["path"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch("[a-f0-9]{40}", ref):
        raise ValueError("invalid snapshot")
    if path.lower() not in {"readme.md", "readme.markdown"}:
        raise ValueError("unexpected file")
    url = f"https://raw.githubusercontent.com/{repo}/{ref}/{path}"
    with urllib.request.urlopen(url, timeout=30) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise ValueError(repo)
    (root / (repo.replace("/", "--") + ".md")).write_bytes(data)
PY
~~~

Use the same shell for the comparison.

~~~sh
cp research/*.py research/readmes.json "$work/research/"
git show 75d3b8b9ed2b9f3646b54e0fae52e99c2413b0da:check_links.py > "$work/previous.py"
git show 74b062b901ac2979c3193ac39245bd25e9c123f3:check_links.py > "$work/check_links.py"
python "$work/research/readme_test.py" "$work/docs" "$work/previous.py" > "$work/result.json"
diff research/readme-results.json "$work/result.json"
~~~
