# Where did the file go?

Moving a file called `guide.md` into `guides/quick start/` breaks ordinary links. A useful repair should keep the reader's source folder, query string and heading in mind. [Try the Git reviewer](../README.md#where-did-the-file-go) to see suggestions on staged changes or commits. The original warning stays visible until the link is fixed.

## Would the proposed address actually work?

The [rename replay](rename_replay.py) builds a disposable project. It combines 12 directory names with 12 file stems, including spaces, accents, Chinese characters, literal percent signs, brackets and hash signs. Each of the 144 combinations appears in eight conditions. Two source pages use inline links, HTML, images and references. The expected destination comes from the planned move. Source lines and link types are recorded before running the reviewer.

| Condition | Newly missing paths | Suggestions |
| --- | ---: | ---: |
| Unique identical Markdown file | 1,152 | 1,152 |
| Missing heading | 1,152 | 288 |
| Ambiguous heading | 1,152 | 288 |
| Text changed during the move | 1,152 | 0 |
| More than one previous copy | 1,152 | 0 |
| More than one new copy | 1,152 | 0 |
| Destination already existed | 1,152 | 0 |
| File removed without a replacement | 1,152 | 0 |

In the two heading controls, only the image syntax addresses the file without a fragment. Those links test path resolution alone. The fixture does not expect a Markdown file to render as an image.

The staged and committed results agreed after removing the expected head metadata. All 1,728 proposed addresses resolved to their intended paths and kept the original query and fragment. The experiment then applied them inside the disposable project. All 1,728 findings cleared, 7,488 remained and no new ones appeared. This measures these invented cases. A file with identical contents can still serve a different purpose.

## What does a large Git review write to disk?

The [inventory replay](git_inventory.py) builds a bare Git repository with two Markdown files, 100,000 generated image paths and an extra nested asset. The guide swaps sections during the second change. The last change restores a directory with a different child. Only the test harness counts files in each temporary snapshot.

| Change | Earlier temporary files across both trees | Revised temporary files | Result |
| --- | ---: | ---: | --- |
| Add an unrelated binary | 200,007 | 4 | No new problems |
| Remove a linked file and the only file under a linked directory | 200,006 | 4 | Two new problems and one possible section move |
| Restore the file and the directory | 200,006 | 4 | Two problems cleared |

The full sorted JSON report digests matched between the [earlier](https://github.com/DioExodus99/codex-oss-starter/tree/e8851a61cdc0a670bde364d6437647b9e07c3254) and [revised](https://github.com/DioExodus99/codex-oss-starter/tree/deed8f29f32658d53095d5ccc1bb9e655617eb0c) reviewers. The earlier asset files were empty placeholders. The new reviewer still keeps Git inventories in memory. The count excludes Git's own storage and cannot predict total runtime or memory use.

## Reproduce

The [recorded results](git-paths.json) include the experiment digests. We used Python 3.12 and 3.13 on Linux with Git 2.56.1. The rename test covered both Git object formats. The inventory test fixes the object format to SHA-1 so the commit IDs in the reports can be compared. The generators need no network access. Use Python with assertions enabled.

For a quick run on the current source, use the defaults. Only the replay code writes repairs, and only to synthetic data.

~~~sh
python research/rename_replay.py
python research/git_inventory.py
~~~

To recreate the recorded files from a clone, use Bash with both revisions available. The earlier inventory run needs room for more than 200,000 files. The script prints optional timings to standard error.

~~~sh
set -eu
work=$(mktemp -d)
echo "$work"
for version in old new
do
  rev=e8851a61cdc0a670bde364d6437647b9e07c3254
  if [ "$version" = new ]; then rev=deed8f29f32658d53095d5ccc1bb9e655617eb0c; fi
  mkdir -p "$work/$version/research"
  cp research/rename_replay.py research/git_inventory.py "$work/$version/research/"
  for file in check_links.py compare_sections.py review_docs.py review_git.py
  do
    git show "$rev:$file" > "$work/$version/$file"
  done
  python3 "$work/$version/research/git_inventory.py" --assets 100000 > "$work/$version.json"
done
for fmt in sha1 sha256
do
  python3 "$work/old/research/rename_replay.py" --width 12 --object-format "$fmt" > "$work/$fmt.json"
done
python3 - "$work" <<'PY'
import json, pathlib, sys
work = pathlib.Path(sys.argv[1])
saved = json.loads(pathlib.Path("research/git-paths.json").read_bytes())
for group in ("inventory", "rename"):
    for key, expected in saved[group].items():
        assert json.loads((work / (key + ".json")).read_bytes()) == expected, key
print("All four records match.")
PY
~~~
