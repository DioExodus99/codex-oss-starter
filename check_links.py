"""Check simple inline Markdown links within a local directory."""
import argparse
import html
import os
import re
import string
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
IGNORE = {".git", ".venv", "node_modules", "__pycache__"}
END = re.compile(r"""(?:[ \t]+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\)))?[ \t]*\)""")
TICKS = re.compile(r"`+")
ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])|&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[a-zA-Z][a-zA-Z0-9]+);")


def destination(line, start):
    """Read one destination, respecting balanced parentheses and backslashes."""
    while start < len(line) and line[start] in " \t":
        start += 1
    angled = line.startswith("<", start)
    start += int(angled)
    i = start
    depth = 0
    while i < len(line):
        char = line[i]
        if char == "\\" and i + 1 < len(line) and line[i + 1] in string.punctuation:
            i += 2
            continue
        if angled:
            if char == ">":
                break
            if char in "<\n":
                return None
        elif char.isspace():
            break
        elif char == "(":
            depth += 1
        elif char == ")":
            if depth == 0:
                break
            depth -= 1
        i += 1
    if depth or i == start or i >= len(line):
        return None
    end = END.match(line, i + int(angled))
    if end:
        raw = line[start:i]
        return ESCAPE.sub(lambda m: m[1] or html.unescape(m[0]), raw), end.end()


def inline(line):
    # Pair equal-length runs. Skipping code in place keeps text on either
    # side separate, so a code span cannot join a label to a destination.
    runs = list(TICKS.finditer(line))
    closing = {}
    following = {}
    for run in reversed(runs):
        width = run.end() - run.start()
        closing[run.start()] = following.get(width, run.end())
        following[width] = run.end()
    i = brackets = 0
    while i < len(line):
        if i in closing:
            i = closing[i]
            continue
        if line.startswith("<!--", i):
            end = line.find("-->", i + 4)
            if end < 0:
                break
            i = end + 3
            continue
        if line[i] == "\\":
            i += 2
            continue
        if line[i] == "[":
            brackets += 1
        elif line[i] == "]" and brackets:
            brackets -= 1
            if line.startswith("](", i):
                if i + 2 == len(line):
                    yield None  # The destination may begin on the next line.
                    return
                parsed = destination(line, i + 2)
                if parsed:
                    target, i = parsed
                    yield target
                    continue
        i += 1


def targets(lines):
    fence = None
    paragraph = False
    comment = False
    continuation = None
    for number, line in enumerate(lines, 1):
        quoted = re.match(r"^ {0,3}>[ \t]?", line)
        if quoted:
            line = line[quoted.end():]
        if fence and in_quote and not quoted:
            fence = None
        if fence:
            if bool(quoted) == in_quote and fence.fullmatch(line):
                fence = None
            continue
        if comment or re.match(r"^ {0,3}<!--", line):
            comment = "-->" not in line
            continuation = None
            paragraph = False
            continue
        opener = FENCE.match(line)
        if opener:
            marks = opener[1]
            fence = re.compile(r" {0,3}" + marks[0] + "{%d,}" % len(marks) + r"\s*")
            continuation = None
            in_quote = bool(quoted)
            paragraph = False
            continue
        if not paragraph and line.startswith(("    ", "\t")):
            continue
        paragraph = bool(line.strip())
        if continuation:
            previous, was_quoted = continuation
            continuation = None
            if paragraph and was_quoted == bool(quoted):
                parsed = destination(line, 0)
                if parsed:
                    yield previous, parsed[0]
                    line = line[parsed[1]:]
        for target in inline(line.rstrip()):
            if target is None:
                continuation = number, bool(quoted)
            else:
                yield number, target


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
