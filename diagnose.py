"""Investigate a documentation finding with a read-only Question Tree."""
import argparse
from difflib import get_close_matches
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from check_links import anchor_counts, local_path, print_output, scan


def choose(question, options):
    print(question)
    for index, option in enumerate(options, 1):
        print_output(f"  {index}. {option}")
    while True:
        try:
            answer = input("Number or q to stop > ").strip().lower()
        except EOFError:
            return None
        if answer == "q":
            return None
        if answer.isdecimal() and len(answer) <= 9 and 1 <= int(answer) <= len(options):
            return int(answer)
        print("Choose a listed number or q.")


def alternatives(root, item):
    """Show only unique IDs from the affected Markdown file."""
    url = urlsplit(item.target)
    path = unquote(url.path)
    source, reason = local_path(root, root, item.source)
    if reason:
        return []
    base = root if path.startswith("/") else source.parent
    dest, reason = local_path(root, base, path.lstrip("/")) if path else (source, None)
    if reason or not dest.is_file() or dest.is_symlink():
        return []
    with dest.open(encoding="utf-8-sig") as handle:
        counts = anchor_counts(list(handle))
    unique = sorted(key for key, count in counts.items() if key and count == 1)
    return get_close_matches(unquote(url.fragment), unique, n=3, cutoff=0.45)


def investigate(root, item):
    if item.reason == "missing anchor":
        branch = choose("What happened to the section?",
                        ["The heading changed", "The section moved to another page", "Unsure"])
        if branch is None:
            return
        if branch == 2:
            print("Find the new page and verify its heading. Update both the path and fragment.")
            return
        if branch == 3:
            print("Compare the last working version with this one before choosing a replacement.")
        try:
            matches = alternatives(root, item)
        except (OSError, UnicodeError):
            matches = []
        if matches:
            print("Similar unique IDs on the destination page (verify the section text first)")
            for name in matches:
                print_output(f"  #{name}")
        else:
            print("No similar unique ID found. Check the rendered heading or restore a stable ID.")
    elif item.reason == "missing":
        branch = choose("Where should the destination be?",
                        ["A new location", "The original location", "Unsure"])
        if branch:
            print(("Update the relative path and check the fragment on the new page.",
                   "Restore the missing file and check spelling and capitalization.",
                   "Check the last working version for a rename or deletion before editing.")[branch - 1])
    else:
        print({
            "ambiguous anchor": "Give duplicate HTML markers distinct IDs and verify the intended section.",
            "outside root": "Check the project root and the number of parent directories in the link.",
            "symlink path": "Use a direct path inside the project. Symlinks are skipped.",
            "invalid path": "Check the link syntax and percent encoding.",
            "invalid UTF-8": "Check the encoding and save a UTF-8 copy before retrying.",
        }.get(item.reason, "Check that the document or directory is readable and retry."))


def guide(root):
    count, findings = scan(root, anchors=True)
    print(f"Markdown files: {count}. Problems: {len(findings)}.")
    if not count and not findings:
        print("No Markdown files found. Check the folder.")
        return 1
    if not findings:
        return 0
    selected = choose("Which finding should we investigate?", [item.message() for item in findings])
    if selected:
        investigate(root, findings[selected - 1])
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--demo", action="store_true", help="practice with a temporary broken link")
    args = parser.parse_args()
    if args.demo:
        if args.folder is not None:
            parser.error("choose a folder or --demo")
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "index.md").write_text("[Install](guide.md#install)", encoding="utf-8")
            (root / "guide.md").write_text("## Quick install", encoding="utf-8")
            print("Practice example. The heading changed from Install to Quick install.")
            return 0 if guide(root) == 1 else 1
    root = args.folder or Path.cwd()
    if not root.is_dir():
        parser.error("expected a directory")
    return guide(root.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
