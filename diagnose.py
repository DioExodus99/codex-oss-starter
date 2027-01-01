"""Investigate a documentation finding with a read-only Question Tree."""
import argparse
from difflib import get_close_matches, SequenceMatcher
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from check_links import anchor_counts, display_text, local_path, lookup_url, print_output, scan


def choose(question, options):
    print(question)
    for index, option in enumerate(options, 1):
        print_output(f"  {index}. {display_text(option)}")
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


def compatible_slug(fragment, candidate, score):
    """Keep numbers and word order intact, even when the overall score is high."""
    # A version or duplicate-heading suffix can distinguish two real destinations.
    if re.findall(r"\d+", fragment) != re.findall(r"\d+", candidate):
        return False
    left = re.findall(r"[^_-]+", fragment)
    right = re.findall(r"[^_-]+", candidate)
    if not left or not right:
        return False
    if len(left) == len(right) == 1:
        return score >= 0.90 and fragment[0] == candidate[0] and fragment[-1] == candidate[-1]
    if not any(len(word) >= 3 for word in set(left).intersection(right)):
        return False
    # Strip matching context on both sides. A long shared prefix such as
    # "server-api" should not outweigh a change from "start" to "stop".
    while left and right and left[-1] == right[-1]:
        left.pop()
        right.pop()
    start = 0
    while start < min(len(left), len(right)) and left[start] == right[start]:
        start += 1
    left, right = left[start:], right[start:]
    if not left or not right:
        return len(left) + len(right) <= 1
    return (len(left) == len(right) == 1 and left[0][0] == right[0][0]
            and SequenceMatcher(None, left[0], right[0]).ratio() >= 0.80)


def alternatives(root, item):
    """Return compatible unique IDs and, for generated headings, their lines."""
    url = urlsplit(lookup_url(item.target))
    fragment = unquote(url.fragment)
    if not 3 <= len(fragment) <= 128:
        return []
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
    # Filter version and duplicate-heading numbers before ranking, so other
    # versions cannot crowd a useful spelling match out of the shortlist.
    numbers = re.findall(r"\d+", fragment)
    unique = (key for key, count in counts.items() if count == 1 and 0 < len(key) <= 128
              and re.findall(r"\d+", key) == numbers)
    matches = []
    for name in get_close_matches(fragment, unique, n=3, cutoff=0.70):
        score = SequenceMatcher(None, name, fragment).ratio()
        # The interactive guide can also show a word completion (start → starting).
        completion = (len(fragment) >= 5 and fragment.isalpha() and name.isalpha()
                      and name.startswith(fragment))
        if completion or compatible_slug(fragment, name, score):
            heading = counts.heading_sections.get(name)
            matches.append((name, heading.line if heading else None))
    return matches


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
            for name, line in matches:
                location = f" (line {line})" if line else ""
                print_output(f"  #{display_text(name)}{location}")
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
            "not a directory": "The target is a file. Remove the trailing slash, %2F or /. from the path.",
            "invalid path": "Check the link syntax and percent encoding.",
            "invalid fragment": "Use UTF-8 after # and remove any NUL byte (%00). Check the rendered heading ID.",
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
