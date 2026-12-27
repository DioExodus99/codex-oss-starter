# Which links need a second look?

## A working link opens the wrong instructions

Follow **Setup** [before the edit](before/guide.md#setup) and [after the edit](after/guide.md#setup).
Both links open a heading called Setup. The second one tells a server operator how to connect a client.
[The server instructions moved to the second Setup](after/guide.md#setup-1).

To see what a reviewer gets, [download and extract the project](https://github.com/DioExodus99/codex-oss-starter/archive/refs/heads/main.zip).
Run these examples from the folder containing `demo.py` with Python 3.10 or newer.

~~~sh
python review_docs.py examples/before examples/after --explain --fail-on never
~~~

Expect **0 new problems and 1 possible retarget**. Check line 3 of [index.md](after/index.md)
and verify the suggested `guide.md#setup-1` before changing the link.
The command leaves both folders untouched. To see a repair that survives reordering, run `python demo.py`.

## A file exists but its heading disappeared

~~~sh
python demo.py --anchors
~~~

Renaming **Install** to **Quick install** leaves three links pointing at `#install`.
A file check passes. The section check finds two links in the README and one in the security guide.
Fixing the README alone leaves the link from the other page broken.

The demo checks each repair in temporary files, then removes them. It recreates the pattern
from [a public Kryn issue](https://github.com/PranavMishra28/kryn/issues/253#issuecomment-7727312548)
with sample text. No Git, packages or network access are needed.

## Try a review on your project

- **Before renaming a heading**, [find incoming links](../README.md#find-links-before-renaming-a-heading).
- **Before committing**, run `python demo.py --staged` with Git installed to see why a fix in your editor can still fail review.
- **On a pull request**, [try the advisory workflow](../README.md#review-a-pull-request-in-ci). It writes a summary without posting a comment.
