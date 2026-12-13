"""Check simple inline Markdown links within a local directory."""
import argparse
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

LINK = re.compile(r'\[[^\]]*\]\(\s*(?:<([^>]+)>|([^()\s]+))(?:\s+"[^"]*")?\s*\)')
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
IGNORE = {".git", ".venv", "node_modules", "__pycache__"}


def targets(lines):
    fence = None
    for number, line in enumerate(lines, 1):
        if fence:
            if fence.fullmatch(line):
                fence = None
            continue
        opener = FENCE.match(line)
        if opener:
            marks = opener[1]
            fence = re.compile(r" {0,3}" + marks[0] + "{%d,}" % len(marks) + r"\s*")
            continue
        for match in LINK.finditer(re.sub(r"`[^`]*`", "", line)):
            yield number, match[1] or match[2]


def problem(root, source, target):
    try:
        url = urlsplit(target)
        if url.scheme or url.netloc or not url.path:
            return None
        path = unquote(url.path)
        base = root if path.startswith("/") else source.parent
        dest = (base / path.lstrip("/")).resolve()
        if not dest.is_relative_to(root):
            return "outside root"
        if not dest.exists():
            return "missing"
    except (ValueError, OSError, RuntimeError):
        return "invalid path"
    return None


def check(root):
    root = root.resolve()
    count = 0
    errors = []

    def unreadable(error):
        errors.append(str(error))

    for folder, dirs, files in os.walk(root, onerror=unreadable):
        dirs[:] = sorted(set(dirs) - IGNORE)
        for name in sorted(files):
            source = Path(folder) / name
            if source.suffix.lower() != ".md" or source.is_symlink():
                continue
            count += 1
            try:
                with source.open(encoding="utf-8") as lines:
                    for number, target in targets(lines):
                        error = problem(root, source, target)
                        if error:
                            errors.append(f"{source.relative_to(root)}:{number}: {error}: {target}")
            except (OSError, UnicodeError) as exc:
                errors.append(f"{source.relative_to(root)}: {exc}")
    return count, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path.cwd())
    args = parser.parse_args()
    if not args.folder.is_dir():
        parser.error("expected a directory")
    count, errors = check(args.folder)
    for error in errors:
        print(error, file=sys.stderr)
    print(f"Markdown files: {count}. Problems: {len(errors)}.")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
