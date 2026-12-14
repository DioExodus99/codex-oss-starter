"""Run a local Markdown review as a GitHub composite action."""
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from review_docs import markdown_report, review_exit_code
from review_git import review_commits


def run(env):
    base, head = env["DOC_REVIEW_BASE"], env["DOC_REVIEW_HEAD"]
    for revision in (base, head):
        if not re.fullmatch(r"[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?", revision):
            raise ValueError("Provide full Git commit IDs for base and head")
    policy = env["DOC_REVIEW_POLICY"]
    if policy not in ("all", "new", "never"):
        raise ValueError("fail-on must be all, new or never")
    edits = env["DOC_REVIEW_EDITS"].lower()
    if edits not in ("true", "false"):
        raise ValueError("follow-edits must be true or false")
    summary = Path(env["GITHUB_STEP_SUMMARY"])
    output = Path(env["GITHUB_OUTPUT"])
    # Treat the optional input as literal lines, never as a file path on the runner.
    addresses = env.get("DOC_REVIEW_BOOKMARKS", "")
    with TemporaryDirectory() as temp:
        bookmarks = None
        if addresses:
            bookmarks = Path(temp) / "saved.txt"
            bookmarks.write_text(addresses, encoding="utf-8")
        report = review_commits(env["GITHUB_WORKSPACE"], base, head, merge_base=True,
                                explain=True, follow_edits=edits == "true", bookmarks=bookmarks)
    counts = dict(new_problems=len(report["introduced"]),
                  possible_moves=len(report["possible_retargets"]),
                  cleared=report["no_longer_reported"])
    with summary.open("a", encoding="utf-8") as handle:
        print(markdown_report(report), file=handle)
    with output.open("a", encoding="utf-8") as handle:
        for key, value in counts.items():
            print(f"{key}={value}", file=handle)
    # Keep contributor-controlled file names and links out of the workflow log.
    print(" ".join(f"{key}={value}" for key, value in counts.items()))
    return review_exit_code(report, policy)


if __name__ == "__main__":
    try:
        sys.exit(run(os.environ))
    except KeyError:
        print("Missing GitHub Actions environment. Run review_git.py locally.", file=sys.stderr)
        sys.exit(2)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Documentation review could not complete ({type(exc).__name__}). "
              "Check inputs, base bookmarks, checkout history, Markdown files and output paths.", file=sys.stderr)
        sys.exit(2)
