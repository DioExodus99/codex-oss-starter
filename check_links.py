"""Check inline and reference Markdown links within a local directory."""
import argparse
import html
import json
import os
import re
import string
import sys
import unicodedata
from bisect import bisect_right
from collections import Counter
from html.parser import HTMLParser
from itertools import chain, groupby
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, unquote, urlsplit

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
IGNORE = {".git", ".venv", "node_modules", "__pycache__"}
TAIL = r"""(?:[ \t\n]+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\)))?[ \t\n]*"""
END = re.compile(TAIL + r"\)")
DEFINITION_END = re.compile(TAIL + r"\Z")
TICKS = re.compile(r"`+")
INLINE_MARK = re.compile(r"[\[\]\\!`<]")
ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])|&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[a-zA-Z][a-zA-Z0-9]+);")


def markdown_unescape(value):
    """Decode punctuation escapes and complete Markdown entities once."""
    def replace(match):
        if match[1]:
            return match[1]
        token = match[0]
        if token.startswith("&#"):
            return html.unescape(token)
        # HTML also accepts some shorter names without a semicolon. That
        # would change the literal Markdown filename &notebook;.md.
        return html.entities.html5.get(token[1:], token)

    return ESCAPE.sub(replace, value) if "&" in value or "\\" in value else value


def destination(line, start, *, as_definition=False, unfinished=None):
    """Read one destination, respecting balanced parentheses and backslashes."""
    while start < len(line) and line[start] in " \t\n":
        start += 1
    angled = line.startswith("<", start)
    start += int(angled)
    i = start
    depth = 0
    nested = []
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
        elif ord(char) <= 32 or ord(char) == 127:
            break
        elif char == "(":
            depth += 1
            if unfinished is not None and line[i - 1] == "]":
                nested.append((depth, i + 1))
        elif char == ")":
            if depth == 0:
                break
            if nested and nested[-1][0] == depth:
                nested.pop()
            depth -= 1
        i += 1
    if depth or (angled and i >= len(line)):
        # A nested bare destination still containing unmatched parentheses
        # at this boundary will fail again. The deepest opener could have a
        # title after whitespace, and <...> follows different rules.
        for level, offset in nested:
            if level < depth and line[offset] != "<":
                unfinished.add(offset)
        return None
    terminator = DEFINITION_END if as_definition else END
    end = terminator.match(line, i + int(angled))
    if end:
        raw = line[start:i]
        return markdown_unescape(raw), end.end()


def copyable_destination(target):
    """Return a local URL that survives pasting into [text](...), or None."""
    def intact(value):
        return (value.isprintable() and "\\" not in value and "`" not in value
                and destination(value + ")", 0) == (value, len(value) + 1))

    if intact(target):
        return target
    # Markdown has already consumed escapes and entities. Re-encode only
    # the components we decode locally, keeping existing % escapes intact.
    # urlsplit strips some raw whitespace. Don't turn it into filename bytes.
    if (target and ord(target[0]) <= 32) or any(c in target for c in "\r\n\t"):
        return None
    address, marker, fragment = target.partition("#")
    path, question, query = address.partition("?")
    candidate = (quote(path, safe="/%") + question + query
                 + marker + quote(fragment, safe="%"))
    return candidate if intact(candidate) else None


LABEL = re.compile(r"\[((?:\\.|[^\\\[\]\n]){0,999})\]")
NEXT_LABEL = re.compile(r"\[((?:\\.|[^\\\[\]]){0,999})\]")
DEFINITION = re.compile(r"^ {0,3}" + LABEL.pattern + r":(.*)$")
FOOTNOTE = re.compile(r"^ {0,3}\[\^([^\[\]\r\n]{1,998})\]:[ \t]*(.*)$")


def label_key(text):
    return " ".join(text.split()).casefold()


def definition(line):
    match = DEFINITION.match(line)
    if not match:
        return None
    key = label_key(match[1])
    value = match[2].rstrip()
    parsed = destination(value, 0, as_definition=True)
    if key and parsed and (parsed[0] or value.lstrip().startswith("<>")) and parsed[1] == len(value):
        return key, parsed[0]


TAG = re.compile(
    r"</?([A-Za-z][A-Za-z0-9-]*)"
    r"(?:\s+[a-zA-Z_:][a-zA-Z0-9_.:-]*"
    r"""(?:\s*=\s*(?:[^\s\"'=<>`]+|"[^"]*"|'[^']*'))?)*\s*/?>"""
)
AUTOLINK = re.compile(r"<[a-zA-Z][a-zA-Z0-9+.\-]{1,31}:[^\x00-\x20<>]*>")


def image_candidates(value):
    """Extract srcset URLs, preserving commas inside URLs and skipping descriptors."""
    spaces = " \t\n\r\f"
    separators = spaces + ","
    pos = 0
    while pos < len(value):
        while pos < len(value) and value[pos] in separators:
            pos += 1
        start = pos
        while pos < len(value) and value[pos] not in spaces:
            pos += 1
        if start == pos:
            return
        url = value[start:pos]
        yield url.rstrip(",")
        if url.endswith(","):
            continue
        # A comma in a parenthesized descriptor does not begin a new URL.
        in_parens = False
        while pos < len(value):
            char = value[pos]
            pos += 1
            if char == "," and not in_parens:
                break
            if char == "(":
                in_parens = True
            elif char == ")":
                in_parens = False


class _HTMLTarget(str):
    """Preserve the attribute value for display and the HTML origin for lookup."""


class _HTMLImage(_HTMLTarget):
    """Keep the URL's origin through inline sorting and image-description removal."""


def lookup_url(target):
    """Trim HTML URL padding before decoding, never encoded or Markdown spaces."""
    return target.strip(" \t\n\r\f") if isinstance(target, _HTMLTarget) else target


class RawLinks(HTMLParser):
    """Only inspect link-bearing attributes. No requests or script execution."""
    def __init__(self, mark_images=False):
        super().__init__()
        self.mark_images = mark_images
        self.links = []
        self.anchors = Counter()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            # HTML keeps the first occurrence of each attribute, even if
            # empty. A matching name and id still identify just one location.
            first = {}
            for name, value in attrs:
                if name in ("id", "name"):
                    first.setdefault(name, value)
            self.anchors.update({value for value in first.values() if value})
        if tag not in ("a", "img", "source"):
            return
        keys = {"href"} if tag == "a" else {"src", "srcset"}
        for name, value in attrs:
            if name not in keys:
                continue
            keys.remove(name)
            if value is None:
                continue
            urls = image_candidates(value) if name == "srcset" else (value,)
            kind = _HTMLImage if self.mark_images and (tag == "img" or name == "srcset") else _HTMLTarget
            self.links.extend((self.getpos()[0], kind(url)) for url in urls)


HTML_REFERENCE = re.compile(r"&([A-Za-z][A-Za-z0-9]*;?)")


def protect_literal_ampersand(match):
    """Match the full ASCII name so a shorter legacy entity cannot consume its prefix."""
    name = match[1]
    if name in html.entities.html5 and (
            name.endswith(";") or not match.string.startswith("=", match.end())):
        return match[0]
    return "&amp;" + name


def raw_links(text, anchors=None, *, mark_images=False):
    parser = RawLinks(mark_images)
    try:
        # HTMLParser unescapes attributes using text rules. Only attributes
        # matter here. Protect literal ampersands before its single decoding
        # pass so &notebook and &copy=1 survive, but &notin; still decodes.
        if "&" in text:
            text = HTML_REFERENCE.sub(protect_literal_ampersand, text)
        parser.feed(text)
        parser.close()
    except (AssertionError, ValueError):
        # HTMLParser can reject a malformed declaration. Keep earlier links.
        pass
    if anchors is not None:
        anchors.update(parser.anchors)
    return parser.links


def inline(line, definitions, anchors=None, *, code_spans=None, comments=None, markup=None,
           note_refs=None, mark_images=False):
    """Return destination offsets in reading order for a single paragraph."""
    if code_spans is None and "[" not in line and "<" not in line:
        return []
    # Pair equal-length runs. Skipping code in place keeps text on either
    # side separate, so a code span cannot join a label to a destination.
    runs = list(TICKS.finditer(line))
    closing = {}
    following = {}
    for run in reversed(runs):
        width = run.end() - run.start()
        closing[run.start()] = following.get(width, run.end())
        # Outside code, an escape can consume just the first backtick.
        # Inside code, the full run still closes an earlier span.
        if width > 1 and run.start() and line[run.start() - 1] == "\\":
            closing[run.start() + 1] = following.get(width - 1, run.end())
        following[width] = run.end()
    i = 0
    brackets = []
    found = []
    pending_anchors = []
    active_image = 0
    last_link = -1
    unfinished = set()
    # Jump between syntax characters in the original string. Keeping the
    # offsets intact matters for wrapped labels and links after code spans.
    while mark := INLINE_MARK.search(line, i):
        i = mark.start()
        if i in closing:
            if code_spans is not None:
                start = TICKS.match(line, i).end()
                if start < closing[i]:
                    code_spans.append((i, closing[i], start - i))
            i = closing[i]
            continue
        if line.startswith("<!--", i):
            end = line.find("-->", i + 4)
            if end >= 0:
                if comments is not None:
                    comments.append((i, end + 3))
                i = end + 3
                continue
        if line[i] == "<":
            auto = AUTOLINK.match(line, i)
            if auto:
                i = auto.end()
                continue
            tag = TAG.match(line, i)
            if tag:
                if markup is not None:
                    markup.append((i, tag.end()))
                name = tag[1].lower()
                if name in ("a", "img", "source"):
                    # A tag inside an unfinished image might still render.
                    # Defer just those IDs until we know which images resolved.
                    sink = anchors
                    if name == "a" and active_image and anchors is not None and not tag[0].startswith("</"):
                        sink = Counter()
                        pending_anchors.append((i, sink))
                    found.extend((i, dest) for _, dest in raw_links(tag[0], sink, mark_images=mark_images))
                i = tag.end()
                continue
        if line[i] == "\\":
            i += 2
            continue
        if line[i] == "!" and line.startswith("![", i):
            active_image += 1
            brackets.append((i + 1, True, len(found)))
            i += 2
            continue
        if line[i] == "[":
            brackets.append((i, False, len(found)))
        elif line[i] == "]" and brackets:
            opening, image, start = brackets.pop()
            if (note_refs is not None and not brackets and not image
                    and i - opening <= 1000 and line.startswith("[^", opening)):
                note_refs.add(label_key(line[opening + 2:i]))
            if image:
                active_image -= 1
            elif opening < last_link:
                # Even a link in an image description disables earlier link
                # openers. The image itself can still resolve and hide its alt links.
                i += 1
                continue
            parsed = None
            if line.startswith("](", i) and i + 2 not in unfinished:
                parsed = destination(line, i + 2, unfinished=unfinished)
            if not parsed and definitions:
                label = NEXT_LABEL.match(line, i + 1)
                if label and label[1]:
                    key = label_key(label[1])
                elif i - opening <= 1000:
                    key = label_key(line[opening + 1:i])
                else:
                    key = ""
                if key in definitions:
                    parsed = definitions[key], label.end() if label else i + 1
            if parsed:
                if markup is not None:
                    # Keep label text and hide the delimiters, URL, title or reference.
                    markup.append((opening - int(image), opening + 1))
                    markup.append((i, parsed[1]))
                target, i = parsed
                if image:
                    # Children in an image description contribute alt text only.
                    del found[start:]
                    while pending_anchors and pending_anchors[-1][0] > opening:
                        pending_anchors.pop()
                else:
                    last_link = opening
                found.append((opening, target))
                continue
        i += 1
    for _, ids in pending_anchors:
        anchors.update(ids)
    # A linked image closes before its parent. Emit the parent first.
    return sorted(found, key=lambda pair: pair[0])


QUOTE = re.compile(r"^ {0,3}>[ \t]?")
BULLET = re.compile(r"^ {0,3}(?:[*+-]|(?P<number>[0-9]{1,9})[.)])(?:[ \t]+|$)")
TASK_MARKER = re.compile(r"\[[ xX\t]\](?=[ \t]|$)")
HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
SETEXT = re.compile(r" {0,3}(=+|-+)[ \t]*")
RULE = re.compile(r"^ {0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$")
RAW = re.compile(r"^ {0,3}<(script|pre|style|textarea)(?:[ \t>]|$)", re.I)
BLOCK = re.compile(
    r"^ {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|"
    r"col|colgroup|details|dialog|dir|div|dl|dt|dd|fieldset|figure|figcaption|footer|"
    r"form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|"
    r"menuitem|nav|noframes|ol|optgroup|option|p|param|search|section|summary|table|"
    r"tbody|td|tfoot|th|thead|title|tr|track|ul)(?:[ \t>]|/?>|$)",
    re.I,
)


LEADING = re.compile(r"^[ \t]*(?:(?:[*+-]|[0-9]{1,9}[.)]|>)[ \t]+)*")


def html_block_end(line):
    """HTML that interrupts a paragraph ends at a delimiter or a blank line."""
    if "<" not in line[:4]:
        return None
    if raw := RAW.match(line):
        return f"</{raw[1].lower()}>"
    if BLOCK.match(line):
        return ""
    if re.match(r"^ {0,3}<!--", line):
        return "-->"
    if re.match(r"^ {0,3}<\?", line):
        return "?>"
    if re.match(r"^ {0,3}<!\[CDATA\[", line):
        return "]]>"
    if re.match(r"^ {0,3}<![A-Z]", line):
        return ">"
    return None


def standalone_tag(line):
    value = line.strip()
    if value.startswith("</"):
        return re.fullmatch(r"</[a-zA-Z][a-zA-Z0-9-]*\s*>", value)
    return TAG.fullmatch(value)


def expand_indent(line):
    """Tabs advance to four-column stops in indentation, not inside URLs."""
    if "\t" not in line:
        return line
    prefix = LEADING.match(line)[0]
    return prefix.expandtabs(4) + line[len(prefix):]


def containers(line, limit=None):
    depth = 0
    while (limit is None or depth < limit) and (match := QUOTE.match(line)):
        line = line[match.end():]
        depth += 1
    return depth, line


def block_body(line, depth, indent, inner_depth):
    """Consume only the quote, list indentation and inner quote that opened a block."""
    seen, rest = containers(line, depth)
    if seen != depth or (rest.strip() and not rest.startswith(" " * indent)):
        return None
    seen, rest = containers(rest[indent:], inner_depth)
    return rest if seen == inner_depth else None


def read_definition(line, prefix, remaining, position):
    """Return (key, path, lines consumed) without committing a failed parse."""
    if not line.lstrip(" \t").startswith("["):
        return None
    best = None
    value = line
    # Limit speculative reads on malformed input. This is a lightweight
    # checker, so exceptionally long reference titles may be ignored.
    for extra in range(32):
        match = DEFINITION.match(value)
        if match:
            entry = definition(value)
            if entry:
                best = (*entry, extra)
            elif match[2].strip() and not re.search(r"""\s["'(]""", match[2]):
                return best
        elif len(value) > 1003 or "]" in value:
            return best
        if position + extra >= len(remaining):
            break
        raw = expand_indent(remaining[position + extra].rstrip("\r\n"))
        below = block_body(raw, *prefix)
        if below is None:
            # Lazy continuation can omit a prefix, but a new list outside
            # the original container cannot continue a reference title.
            level, below = containers(raw)
            depth, _, inner_depth = prefix
            if level > depth + inner_depth or BULLET.match(below):
                break
        if (not below.strip() or QUOTE.match(below) or HEADING.match(below)
                or RULE.fullmatch(below) or FENCE.match(below)
                or SETEXT.fullmatch(below) or html_block_end(below) is not None):
            break
        # As in prose, only a nonempty bullet or a list starting at 1
        # interrupts a paragraph. A later numbered step can be title text.
        bullet = BULLET.match(below)
        if (bullet and bullet.end() < len(below)
                and (not bullet["number"] or int(bullet["number"]) == 1)):
            break
        # Only the first title line needs an opening delimiter. Keep the
        # complete destination as a fallback while the title is unfinished.
        if best and best[2] == extra and not below.lstrip().startswith(("'", '"', "(")):
            break
        value += " " + below.lstrip()
    return best


def read_note(first, source, number):
    """Keep the source offsets of ordinary top-level footnotes and indented continuations."""
    lines = [first]
    while number < len(source):
        line = expand_indent(source[number].rstrip("\r\n"))
        if line.startswith("    "):
            line = line[4:]
        elif line.strip():
            # Only prose can continue across a dedent. A new unindented
            # paragraph after a fence or heading belongs to the main page.
            previous = lines[-1]
            if (not previous.strip() or FENCE.match(previous) or HEADING.match(previous)
                    or RULE.fullmatch(previous) or html_block_end(previous) is not None
                    or standalone_tag(previous) or FOOTNOTE.match(line) or QUOTE.match(line)
                    or BULLET.match(line) or HEADING.match(line) or RULE.fullmatch(line)
                    or FENCE.match(line) or html_block_end(line) is not None):
                break
        lines.append(line)
        number += 1
    return lines


def content(lines, definitions, *, notes=None, underlines=None):
    """Collect block-level definitions and yield numbered lines grouped by paragraph."""
    fence = html_end = None
    raw_group = 0
    last_top_html = None
    quoted_definition_end = None
    source = list(lines)
    depth = inner_depth = group = list_indent = 0
    parents = [0]
    paragraph = False
    paragraph_prefix = (0, 0, 0)
    lazy_quote = empty_item = False
    number = 0
    while number < len(source):
        line = expand_indent(source[number].rstrip("\r\n"))
        number += 1
        # A quote or bullet *inside* a fence is literal text. Strip only the
        # container that was open when the fence started.
        if fence or html_end is not None:
            rest = block_body(line, depth, list_indent, inner_depth)
            if rest is not None:
                if fence:
                    if fence.fullmatch(rest):
                        fence = None
                else:
                    last_top_html = number if not (depth or list_indent) else None
                    yield number, rest, raw_group
                    if (not html_end and not rest.strip()) or (html_end and html_end in rest.lower()):
                        html_end = None
                continue
            fence = html_end = None

        # An underline must stay inside the original paragraph's quotes and
        # list indentation, even when intervening prose omitted the prefix.
        if paragraph and line.rstrip(" \t").endswith(("=", "-")):
            body = block_body(line, *paragraph_prefix)
            if body is not None and (underline := SETEXT.fullmatch(body)):
                if underlines is not None:
                    underlines[group] = 1 if underline[1][0] == "=" else 2
                paragraph = False
                continue

        # Immediately following a quoted definition, an indented quote
        # marker can continue the paragraph instead of opening a code block.
        if (quoted_definition_end == number - 1 and line.startswith("    ")
                and line.lstrip(" ").startswith(">")):
            paragraph = True
        # Quotes directly under a list item start after its indentation.
        # Leave the inner prefix in place until we have consumed the list.
        quote_depth, line = containers(line, depth if list_indent else None)
        if list_indent and quote_depth == depth:
            extra, rest = containers(line)
            if extra and (not line.startswith(" " * list_indent) or BULLET.match(rest)):
                # A dedented quote or a new list inside the quote starts its own context.
                quote_depth += extra
                line = rest
        if depth != quote_depth:
            # Ordinary prose may continue a quote without repeating its marker.
            paragraph = paragraph and quote_depth < depth
            lazy_quote = paragraph
            depth = quote_depth
            inner_depth = 0
            parents = [0]
            list_indent = 0
        if not line.strip():
            paragraph = False
            if empty_item and len(parents) > 1:
                parents.pop()
                list_indent = parents[-1]
            empty_item = False
            continue
        empty_item = False
        if not paragraph:
            lazy_quote = False

        leading = len(line) - len(line.lstrip(" "))
        interrupts = paragraph and not lazy_quote and leading >= list_indent
        if leading >= list_indent:
            line = line[list_indent:]
        else:
            # Test block markers relative to the enclosing list's indentation.
            parent = bisect_right(parents, leading) - 1
            rest = line[parents[parent]:]
            if (not paragraph or BULLET.match(rest) or HEADING.match(rest) or
                    FENCE.match(rest) or RULE.fullmatch(rest) or html_block_end(rest) is not None):
                del parents[parent + 1:]
                list_indent = parents[-1]
                line = rest
        if RULE.fullmatch(line):
            paragraph = False
            continue
        task = None
        while bullet := BULLET.match(line):
            # A numbered list can interrupt prose only when it starts at 1.
            empty = bullet.end() == len(line)
            if empty and paragraph:
                break
            if interrupts and bullet["number"] and int(bullet["number"]) != 1:
                break
            paragraph = False
            interrupts = False
            spaces = len(bullet[0]) - len(bullet[0].rstrip())
            width = len(bullet[0].rstrip()) + (1 if empty or spaces > 4 else spaces)
            empty_item = empty
            list_indent += width
            parents.append(list_indent)
            line = "" if empty else line[width:]
            task = TASK_MARKER.match(line)
            if RULE.fullmatch(line):
                line = ""
                break
        if list_indent or inner_depth:
            nested, line = containers(line)
            if nested != inner_depth:
                paragraph = paragraph and nested < inner_depth
                inner_depth = nested
            if nested and RULE.fullmatch(line):
                paragraph = False
                continue
        if not line.strip():
            paragraph = False
            continue
        if not paragraph and line.startswith(("    ", "\t")):
            continue

        opener = FENCE.match(line)
        if opener and not (opener[1][0] == "`" and "`" in line[opener.end():]):
            marks = opener[1]
            fence = re.compile(r" {0,3}" + marks[0] + "{%d,}" % len(marks) + r"\s*")
            paragraph = False
            continue

        html_end = html_block_end(line)
        if html_end is None and not paragraph and standalone_tag(line):
            html_end = ""
        if html_end is not None:
            # Neighboring top-level HTML blocks share a parse stream.
            # A list or quotation inserts a container boundary in rendered HTML.
            if (last_top_html is None or depth or list_indent or
                    any(s.strip() for s in source[last_top_html:number - 1])):
                raw_group -= 1
            last_top_html = number if not (depth or list_indent) else None
            yield number, line, raw_group
            if html_end and html_end in line.lower():
                html_end = None
            paragraph = False
            continue

        if (notes is not None and not depth and not list_indent
                and (note := FOOTNOTE.match(line)) and note[1].strip()):
            body = read_note(note[2], source, number)
            notes.setdefault(label_key(note[1]), (number, body))
            number += len(body) - 1
            paragraph = False
            continue
        prefix = depth, list_indent, inner_depth
        if not paragraph and (entry := read_definition(line, prefix, source, number)):
            key, target, consumed = entry
            definitions.setdefault(key, target)
            number += consumed
            if depth:
                quoted_definition_end = number
            continue
        heading = HEADING.match(line)
        if not paragraph or heading:
            group += 1
            paragraph_prefix = prefix
        # Only a marker immediately after a list bullet is a checkbox. Leave
        # later [x] references, including ones on the same line, untouched.
        if task:
            line = line[task.end():]
        yield number, line, group
        paragraph = not heading


def document_content(lines, definitions):
    """Include each cited note once, at its definition, even for forward references."""
    notes = {}
    rows = list(content(lines, definitions, notes=notes))
    if not notes:
        return rows
    used = set()
    for group, paragraph in groupby(rows, key=lambda row: row[2]):
        if group >= 0:
            text = "\n".join(line for _, line, _ in paragraph)
            if "[^" in text:
                inline(text, definitions, note_refs=used)
    # Never pair delimiters across notes or between a note and the main text.
    group_id = max((abs(group) for _, _, group in rows), default=0)
    for label, (start, body) in notes.items():
        if label not in used:
            continue
        for group, paragraph in groupby(content(body, definitions), key=lambda row: row[2]):
            group_id += 1
            key = -group_id if group < 0 else group_id
            rows.extend((start + offset - 1, line, key) for offset, line, _ in paragraph)
    rows.sort(key=lambda row: row[0])
    return rows


def targets(lines, *, mark_images=False):
    """Resolve forward references, reporting the opening line of each link."""
    definitions = {}
    body = document_content(lines, definitions)
    for group, rows in groupby(body, key=lambda row: row[2]):
        numbers = []
        offsets = []
        texts = []
        size = 0
        for number, line, _ in rows:
            numbers.append(number)
            offsets.append(size)
            texts.append(line)
            size += len(line) + 1
        text = "\n".join(texts)
        if group < 0:
            for line_number, target in raw_links(text, mark_images=mark_images):
                yield numbers[line_number - 1], target
            continue
        for offset, target in inline(text, definitions, mark_images=mark_images):
            yield numbers[bisect_right(offsets, offset) - 1], target


class Section(NamedTuple):
    line: int
    title: str
    anchor: str
    end_line: int


class AnchorCounts(Counter):
    """Anchor frequencies plus the headings that produced generated IDs."""


# Protect literal syntax until the heading's single Markdown decoding pass.
CODE_ESCAPES = str.maketrans({c: f"&#{ord(c)};" for c in "&<>[]()_\\"})


def protect_heading_code(title):
    spans = []
    inline(title, {}, code_spans=spans)
    parts = []
    offset = 0
    for start, end, width in spans:
        parts.append(title[offset:start])
        code = title[start + width:end - width]
        if code.startswith(" ") and code.endswith(" ") and code.strip(" "):
            code = code[1:-1]
        # Keep the delimiters as boundaries so e.g. <`Type`> cannot form a tag.
        parts.append("`" + code.translate(CODE_ESCAPES) + "`")
        offset = end
    parts.append(title[offset:])
    return "".join(parts)


def strip_underscore_emphasis(text):
    """Pair emphasis at word boundaries, leaving identifier underscores intact."""
    def boundary(char):
        return char.isspace() or unicodedata.category(char)[0] in "PS"

    result = list(text)
    openings = []
    # Consume escaped backslashes in pairs so only an odd one escapes a marker.
    for run in re.finditer(r"\\[\\_]|_+", text):
        start, end = run.span()
        if text[start] != "_":
            continue
        before = text[start - 1] if start else " "
        after = text[end] if end < len(text) else " "
        if not before.isspace() and boundary(after):
            while openings and start < end:
                result[openings.pop()] = result[start] = ""
                start += 1
        if boundary(before) and not after.isspace():
            openings.extend(range(start, end))
    return "".join(result)


def title_slug(text):
    """Normalize a parsed heading without interpreting newly adjacent markup."""
    if "`" in text:
        text = protect_heading_code(text)
    if "_" in text:
        text = strip_underscore_emphasis(text)
    text = markdown_unescape(text).strip().lower()
    return "".join("-" if char == " " else char for char in text
                   if char in " -_" or unicodedata.category(char)[0] in "LMN")


def heading_text(title, definitions=None):
    """Use the same visible link labels for previews, comparisons and IDs."""
    if "[" not in title and "<" not in title:
        return title
    # Removing comments or links first could create a new link or HTML tag.
    hidden = []
    inline(title, definitions or {}, comments=hidden, markup=hidden)
    parts = []
    offset = 0
    # An image nested in a link closes before its parent.
    for start, end in sorted(hidden):
        parts.append(title[offset:start])
        offset = end
    parts.append(title[offset:])
    return "".join(parts).strip()


def slug(title, definitions=None):
    """Approximate GitHub's heading ID for a raw Markdown title."""
    return title_slug(heading_text(title, definitions))


def sections(lines):
    """Return ordinary ATX and setext headings with document-local unique IDs."""
    for heading, _ in section_levels(lines):
        yield heading


def section_levels(lines):
    """Yield each Section with its parsed heading level, including inside containers."""
    definitions = {}
    headings = []
    # Exhausting a group lets the block parser see its terminating underline.
    underlines = {}
    body = content(lines, definitions, notes={}, underlines=underlines)
    for group, rows in groupby(body, key=lambda row: row[2]):
        if group < 0:
            continue
        paragraph = list(rows)
        number, text, _ = paragraph[0]
        heading = HEADING.match(text)
        if heading:
            level = heading[0].count("#")
            # Scan the suffix once instead of retrying a pattern at every
            # space. The opener already consumed a separator in "# ###".
            title = text[heading.end():].rstrip(" \t")
            if title.endswith("#"):
                prefix = title.rstrip("#")
                if not prefix or prefix.endswith((" ", "\t")):
                    title = prefix
            title = title.strip()
        else:
            last = paragraph[-1][0]
            level = underlines.pop(group, None)
            if level is None:
                continue
            title = " ".join(line.strip() for _, line, _ in paragraph)
        headings.append((number, title, number if heading else last + 1, level))

    # Forward references may be defined below the last heading.
    used = set()
    suffix = {}
    for number, title, end_line, level in headings:
        title = heading_text(title, definitions)
        base = title_slug(title)
        anchor = base
        n = suffix.get(base, 0)
        while anchor in used:
            n += 1
            anchor = f"{base}-{n}"
        suffix[base] = n
        used.add(anchor)
        yield Section(number, title, anchor, end_line), level


def anchor_counts(source, headings=None):
    """Count distinct locations per anchor, including explicit HTML markers."""
    if not isinstance(source, (list, tuple)):
        source = list(source)
    if headings is None:
        headings = sections(source)
    headings = list(headings)
    anchors = AnchorCounts(item.anchor for item in headings)
    anchors.heading_sections = {item.anchor: item for item in headings}
    # Only literal HTML can add an explicit anchor to the generated IDs.
    if not any("<" in line for line in source):
        return anchors
    definitions = {}
    image_paragraphs = []
    body = (document_content(source, definitions) if any("[^" in line for line in source)
            else content(source, definitions))
    for group, rows in groupby(body, key=lambda row: row[2]):
        text = "\n".join(line for _, line, _ in rows)
        if "<" in text:
            if group < 0:
                raw_links(text, anchors)
            elif "![" in text:
                # Reference images can be defined below the paragraph.
                image_paragraphs.append(text)
            else:
                inline(text, {}, anchors)
    for text in image_paragraphs:
        inline(text, definitions, anchors)
    return anchors


def anchor_ids(source):
    return set(anchor_counts(source))


def local_path(root, base, path):
    """Check components in order, before a symlink or .. can redirect the lookup."""
    relative = Path(path)
    if relative.anchor:
        return None, "outside root"
    dest = base
    for part in relative.parts:
        if part == "..":
            if dest == root:
                return None, "outside root"
            dest = dest.parent
        else:
            dest = dest / part
            if not dest.is_relative_to(root):
                return None, "outside root"
            if dest.is_symlink():
                return None, "symlink path"
    return dest, None


def decode_component(value):
    """Never replace malformed URL bytes with a different, potentially valid ID."""
    try:
        decoded = unquote(value, errors="strict")
    except UnicodeDecodeError:
        raise ValueError("expected percent-encoded UTF-8") from None
    if "\0" in decoded:
        raise ValueError("NUL is not allowed in a local path or fragment")
    return decoded


def backlink_query(root, target):
    """Interpret a requested destination relative to the scan root."""
    url = urlsplit(target)
    if url.scheme or url.netloc or not url.path or url.query:
        raise ValueError("expected a local path with an optional #fragment")
    dest, reason = local_path(root, root, decode_component(url.path).lstrip("/"))
    if reason:
        raise ValueError(reason)
    return dest, decode_component(url.fragment)


def enters_watched_folder(root, source, dest, folders):
    """Look up the destination and its ancestors, even for a deleted folder."""
    for folder in chain((dest,), dest.parents):
        if folder == root:
            break
        if folder in folders:
            # A source inside the nearest match is also inside any watched parent.
            return not (root / source).is_relative_to(folder)
    return False


def problem(root, source, target, sections_cache=None, *, tracked=None, on_destination=None,
            on_valid_anchor=None, expect_file=None, resolve_path=None):
    try:
        url = urlsplit(lookup_url(target))
        if url.scheme or url.netloc:
            return None
        check_fragment = url.fragment and (sections_cache is not None or on_destination is not None)
        if not url.path and not check_fragment:
            return None
        path = decode_component(url.path)
        base = root if path.startswith("/") else source.parent
        dest = source
        if path:
            dest, reason = (resolve_path or local_path)(root, base, path.lstrip("/"))
            if reason:
                return reason
        fragment = ""
        if check_fragment:
            try:
                fragment = decode_component(url.fragment)
            except ValueError:
                # The file is still a backlink. Keep path failures ahead of anchor errors.
                fragment = None
        if on_destination:
            on_destination(dest, fragment or "")
        # Path removes terminal slashes and dot components, but the URL requires a directory.
        directory = path.endswith(("/", "/."))
        if not dest.exists():
            # Git reviews materialize only Markdown. Other tracked files and
            # directories can be checked against their exact repository paths.
            if tracked is None:
                return "missing"
            name = dest.relative_to(root).as_posix()
            if directory and tracked(name + "/"):
                return None
            if not tracked(name):
                return "missing"
            if (not directory and fragment and expect_file and expect_file(dest, fragment)
                    and tracked(name + "/")):
                return "expected Markdown file"
            return "not a directory" if directory else None
        if directory and not dest.is_dir():
            return "not a directory"
        if sections_cache is None or fragment == "" or dest.suffix.lower() != ".md":
            return None
        if not dest.is_file():
            if not directory and fragment and expect_file and expect_file(dest, fragment):
                return "expected Markdown file"
            return None
        if not IGNORE.isdisjoint(dest.relative_to(root).parts):
            return None
        if fragment is None:
            return "invalid fragment"
        if dest not in sections_cache:
            try:
                with dest.open(encoding="utf-8-sig") as handle:
                    sections_cache[dest] = anchor_counts(list(handle))
            except (OSError, UnicodeError):
                # The file scanner reports unreadable documents separately.
                sections_cache[dest] = None
        anchors = sections_cache[dest]
        if anchors is None:
            return None
        if fragment not in anchors:
            return "missing anchor"
        if anchors[fragment] > 1:
            return "ambiguous anchor"
    except (ValueError, OSError, RuntimeError):
        return "invalid path"
    if on_valid_anchor is not None:
        on_valid_anchor(dest, fragment)
    return None


def display_text(value):
    """Keep one line per result and distinguish literal backslashes from escapes."""
    if value.isprintable():
        return value.replace("\\", "\\\\")
    return "".join(c if c.isprintable() and c != "\\" else c.encode("unicode_escape").decode("ascii")
                   for c in value)


class Finding(NamedTuple):
    source: str
    line: int | None
    reason: str
    target: str | None

    def message(self):
        if self.line is None:
            return f"{self.source}: {self.reason}"
        return f"{self.source}:{self.line}: {self.reason}: {self.target}"


class SiteImageFinding(NamedTuple):
    source: str
    line: int
    reason: str
    target: str
    site_path: str

    def message(self):
        return f"{self.source}:{self.line}: {self.reason}: {self.target} (check {self.site_path})"


def directory_image(root, source, line, target):
    """Simulate a page/ URL for a raw image that already passed its source check."""
    if source.stem.lower() in ("index", "readme"):
        return None
    url = urlsplit(lookup_url(target))
    if url.scheme or url.netloc or not url.path:
        return None
    path = decode_component(url.path)
    if path.startswith("/"):
        return None
    # Include the page directory in the walk so even a symlink at that
    # first component is rejected before looking at anything beneath it.
    relative = source.stem + "/" + path
    site_path = source.parent / relative
    try:
        dest, reason = local_path(root, source.parent, relative)
        if reason is None:
            site_path = dest
            if dest.is_file():
                if not path.endswith(("/", "/.")):
                    return None
                reason = "not a directory"
            else:
                reason = "missing" if not dest.exists() else "expected image file"
    except (OSError, RuntimeError, ValueError):
        # A second lookup failure must not stop the rest of this document.
        reason = "invalid path"
    return SiteImageFinding(source.relative_to(root).as_posix(), line, reason + " at directory URL",
                            str(target), site_path.relative_to(root).as_posix())


def scan(root, *, anchors=False, on_link=None, tracked=None, on_reference=None,
         on_document=None, on_missing_anchor=None, on_valid_anchor=None, previous_links=(),
         resolve_path=None, directory_urls=False):
    """Return a deterministic file count and structured findings.

    With anchors enabled, on_valid_anchor receives only verified, unique local
    Markdown targets. Use on_reference to also see missing destinations.
    For targets absent from disk, tracked(name) can confirm a file or directory.
    A name ending in "/" asks tracked to confirm a directory specifically.
    During comparison, previous_links identifies verified (source, path,
    fragment) keys that still need a file even if a folder took its place.
    Git snapshots can supply a per-review resolver. Ordinary scans always
    walk the live path components again, including symlink checks.
    Use directory_urls only with real folders to simulate raw HTML image paths.
    """
    root = root.resolve()
    count = 0
    findings = []
    cache = {} if anchors else None

    destination = None

    def record(dest, fragment):
        # Called synchronously for the current link, before existence checks.
        nonlocal destination
        destination = (dest, fragment)
        if on_reference:
            on_reference(location, number, target, dest, fragment)

    def verified(dest, fragment):
        on_valid_anchor(location, number, target, dest, fragment)

    def expect_file(dest, fragment):
        return (location, dest.relative_to(root).as_posix(), fragment) in previous_links

    def unreadable(error):
        folder = Path(error.filename) if error.filename else root
        location = folder.relative_to(root).as_posix() if folder.is_relative_to(root) else "."
        findings.append(Finding(location, None, "unreadable directory", None))

    for folder, dirs, files in os.walk(root, onerror=unreadable):
        dirs[:] = sorted(set(dirs) - IGNORE)
        for name in sorted(files):
            source = Path(folder) / name
            if source.suffix.lower() != ".md" or source.is_symlink() or not source.is_file():
                continue
            count += 1
            location = source.relative_to(root).as_posix()
            if on_document is not None:
                on_document(location)
            try:
                with source.open(encoding="utf-8-sig") as lines:
                    for number, target in targets(lines, mark_images=directory_urls):
                        error = problem(root, source, target, cache, tracked=tracked,
                                        resolve_path=resolve_path,
                                        on_destination=record if on_reference or on_missing_anchor else None,
                                        on_valid_anchor=verified if on_valid_anchor else None,
                                        expect_file=expect_file if previous_links else None)
                        if error:
                            item = Finding(location, number, error, target)
                            findings.append(item)
                            if error == "missing anchor" and on_missing_anchor:
                                # Use the same destination and IDs the checker just validated.
                                dest, fragment = destination
                                on_missing_anchor(item, dest, fragment, cache[dest])
                        else:
                            if directory_urls and isinstance(target, _HTMLImage):
                                issue = directory_image(root, source, number, target)
                                if issue:
                                    findings.append(issue)
                            if on_link is not None:
                                on_link(source, number, target)
            except UnicodeError:
                findings.append(Finding(location, None, "invalid UTF-8", None))
            except OSError:
                findings.append(Finding(location, None, "unreadable file", None))
    return count, findings


def check(root):
    """Keep the original Python interface for callers that expect strings."""
    count, findings = scan(root)
    return count, [item.message() for item in findings]


def print_output(message):
    """Keep the chosen stdout encoding and escape only unsupported characters."""
    try:
        print(message)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or "ascii"
        print(message.encode(encoding, "backslashreplace").decode(encoding))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--format", choices=("text", "json"), default="text",
                        help="write a human-readable summary or a JSON report")
    parser.add_argument("--fail-empty", action="store_true",
                        help="return status 1 if no Markdown files were found")
    parser.add_argument("--directory-urls", action="store_true",
                        help="also check relative HTML images as if guide.md were served at guide/")
    parser.add_argument("--backlinks", action="append", metavar="PATH[#ANCHOR]",
                        help="list links to a root-relative file or section (repeatable)")
    parser.add_argument("--links-into", action="append", metavar="FOLDER",
                        help="list links from outside a root-relative folder into it (repeatable)")
    parser.add_argument("--fail-on-backlinks", action="store_true",
                        help="return status 1 when --backlinks or --links-into finds matches")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--anchors-only", action="store_true",
                       help="report broken Markdown fragments and read errors, counting omitted path warnings")
    modes.add_argument("--anchors", action="store_true",
                        help="check fragments against local Markdown headings and custom anchors")
    args = parser.parse_args()
    if not args.folder.is_dir():
        parser.error("expected a directory")
    if args.directory_urls and args.anchors_only:
        parser.error("--directory-urls checks paths and cannot be combined with --anchors-only")
    watching = args.backlinks or args.links_into
    if args.fail_on_backlinks and not watching:
        parser.error("--fail-on-backlinks requires --backlinks or --links-into")
    folders = set()
    backlinks = []
    if watching:
        try:
            root = args.folder.resolve()
            queries = {backlink_query(root, value) for value in args.backlinks or ()}
            for value in args.links_into or ():
                folder, anchor = backlink_query(root, value)
                if anchor or folder == root or (folder.exists() and not folder.is_dir()):
                    raise ValueError(f"expected a subfolder without a fragment: {value}")
                folders.add(folder)
        except (OSError, ValueError, RuntimeError) as exc:
            parser.error(f"invalid backlink destination: {exc}")

    def collect(source, line, target, dest, fragment):
        # A whole-file query also covers every section. Emit each occurrence once.
        exact = (dest, "") in queries or (dest, fragment) in queries
        if exact or (folders and enters_watched_folder(root, source, dest, folders)):
            backlinks.append(dict(source=source, line=line, target=target))

    count, findings = scan(args.folder, anchors=args.anchors or args.anchors_only,
                           on_reference=collect if watching else None, directory_urls=args.directory_urls)
    omitted = 0
    if args.anchors_only:
        total = len(findings)
        path_errors = {"missing", "outside root", "invalid path", "symlink path", "not a directory"}
        findings = [item for item in findings if item.reason not in path_errors]
        omitted = total - len(findings)
    if not count and args.fail_empty:
        findings.append(Finding(".", None, "no Markdown files", None))
    backlink_failure = args.fail_on_backlinks and bool(backlinks)
    if args.format == "json":
        report = {"schema_version": 1, "files": count, "problems": len(findings),
                  "findings": [item._asdict() for item in findings]}
        if args.anchors_only:
            report["omitted_path_warnings"] = omitted
        if watching:
            report["backlinks"] = backlinks
        if args.fail_on_backlinks:
            report["backlink_failure"] = backlink_failure
        print(json.dumps(report))
    else:
        if watching:
            for link in backlinks:
                print_output(display_text(f"{link['source']}:{link['line']}: {link['target']}"))
            print(f"Backlinks: {len(backlinks)}.")
        for item in findings:
            print(display_text(item.message()), file=sys.stderr)
        if args.anchors_only:
            print(f"Anchors only. Path warnings omitted: {omitted}.")
        print(f"Markdown files: {count}. Problems: {len(findings)}.")
        if backlink_failure:
            print("Matched a watched destination (--fail-on-backlinks).", file=sys.stderr)
    return int(bool(findings) or backlink_failure)


if __name__ == "__main__":
    sys.exit(main())
