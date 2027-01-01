"""Review local commits or staged documentation without changing the index."""
import argparse
from bisect import bisect_left
import codecs
from functools import lru_cache
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote, unquote, urlsplit

from check_links import IGNORE, copyable_destination, local_path, lookup_url, problem
from review_docs import ReviewInputError, add_report_options, report_result, review, write_html_report


IGNORED_PARTS = {part.encode("utf-8") for part in IGNORE}
QUOTED_ALTERNATE = re.compile(r'"(?:[^"\\]|\\(?:[abtnvfr"\\]|[0-3][0-7]{2}))*"')


def hook_alternates(value):
    """Keep Git's alternate object paths relative to the hook, even across git -C."""
    # Git permits C-quoted entries containing the list separator. Decode
    # octal escapes as bytes, since several escapes can encode a single letter.
    entries = []
    start = 0
    while start <= len(value):
        if value.startswith('"', start):
            match = QUOTED_ALTERNATE.match(value, start)
            if not match or (match.end() < len(value) and value[match.end()] != os.pathsep):
                return value  # Leave malformed quoting to Git.
            end = match.end()
            try:
                path = os.fsdecode(codecs.escape_decode(os.fsencode(value[start + 1:end - 1]))[0])
            except UnicodeError:
                return value
            if "\0" in path:
                return value
        else:
            end = value.find(os.pathsep, start)
            if end < 0:
                end = len(value)
            path = value[start:end]
            if path.startswith("#"):
                path = ""  # Git ignores unquoted comment entries.
        entry = value[start:end]
        if path and not os.path.isabs(path):
            path = os.path.join(os.getcwd(), path)
            entry = '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'
        entries.append(entry)
        start = end + 1
    return os.pathsep.join(entries)


def isolate_hook_environment(repo, env, git_dir):
    """Scope incoming objects and temporary history boundaries to their repository."""
    keys = ("GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_QUARANTINE_PATH",
            "GIT_SHALLOW_FILE", "GIT_GRAFT_FILE")
    if not git_dir or not any(key in env for key in keys):
        return
    # A receive hook starts in its Git directory. Keep the caller's meaning
    # of relative paths when git -C changes to the selected checkout.
    # An empty GIT_SHALLOW_FILE has its own meaning and must stay empty.
    for key in ("GIT_SHALLOW_FILE", "GIT_GRAFT_FILE", "GIT_OBJECT_DIRECTORY", "GIT_QUARANTINE_PATH"):
        path = env.get(key)
        if path and not os.path.isabs(path):
            env[key] = os.path.join(os.getcwd(), path)
    if alternates := env.get("GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env["GIT_ALTERNATE_OBJECT_DIRECTORIES"] = hook_alternates(alternates)
    caller = Path(git_dir).resolve()
    if caller == Path(repo).resolve():
        return
    # A shallow boundary can hide parents even in a full clone of the same
    # project. Discover the selected repository without the hook's overrides.
    overrides = {key: env.pop(key) for key in keys if key in env}

    def common_dir(*options):
        result = subprocess.run(["git", "--no-pager", *options, "rev-parse", "--git-common-dir"],
                                capture_output=True, env=env)
        if not result.returncode:
            return os.fsdecode(result.stdout.removesuffix(b"\n"))

    selected = common_dir("-C", str(repo))
    if not selected:
        return
    shared = (Path(repo) / selected).resolve()
    # Either side can be a linked worktree. Git understands both its private
    # directory and the .git file pointing there. Compare the common stores.
    if shared == caller:
        env.update(overrides)
    elif origin := common_dir(f"--git-dir={caller}"):
        if Path(origin).resolve() == shared:
            env.update(overrides)


def git(repo, *args, data=None, check_revision=False):
    # Never fetch missing objects, run a pager or use a replacement ref.
    env = dict(os.environ, GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1",
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    git_dir = env.pop("GIT_DIR", None)
    for key in ("GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                "GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS",
                "GIT_ICASE_PATHSPECS"):
        env.pop(key, None)
    isolate_hook_environment(repo, env, git_dir)
    config = ()
    if check_revision:
        # rev-parse --verify can succeed while choosing a tag over a branch.
        # Make this Git diagnostic consistent without touching user settings.
        env["LC_ALL"] = "C"
        config = ("-c", "core.warnAmbiguousRefs=true")
    p = subprocess.run(["git", "--no-pager", "-C", str(repo), *config, *args],
                       input=data, capture_output=True, env=env)
    if p.returncode:
        raise ValueError(f"Git {args[0]} failed. Check the repository and local history.")
    if check_revision:
        for line in p.stderr.splitlines():
            match = re.fullmatch(rb"warning: refname '(.+)' is ambiguous\.?", line)
            if not match:
                continue
            # Git ignores a same-named ref for a full object ID. A shorter
            # prefix can resolve to that ref instead. Use this repo's ID size.
            name = match[1]
            if len(name) == len(p.stdout.strip()) and re.fullmatch(rb"[0-9a-fA-F]+", name):
                continue
            raise ReviewInputError("Ambiguous revision. Use refs/heads/<branch>, "
                                   "refs/tags/<tag> or a full commit ID.")
    return p.stdout


def commit(repo, ref):
    if not ref or ref.startswith("-") or any(c in ref for c in "\r\n\0"):
        raise ValueError("Invalid revision")
    return git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}",
               check_revision=True).decode().strip()


def relative_path(name):
    parts = name.split("/")
    if any(p in ("", ".", "..") or "\\" in p or PureWindowsPath(p).drive for p in parts):
        raise ValueError("Unsupported snapshot path")
    if os.name == "nt" and any(":" in p or p.endswith((" ", ".")) or
                               PureWindowsPath(p).is_reserved() for p in parts):
        raise ValueError("Unsupported Windows snapshot path")
    return Path(*parts)


def markdown_path(name):
    """Exclude ignored Git path components before decoding or creating a file."""
    if not name.lower().endswith(b".md") or not IGNORED_PARTS.isdisjoint(name.split(b"/")):
        return None
    try:
        path = relative_path(name.decode("utf-8"))
    except UnicodeDecodeError:
        raise ReviewInputError("A Markdown path is not valid UTF-8. Check tracked filenames "
                               "in both versions, including the staged index if applicable.") from None
    return path if path.suffix.lower() == ".md" else None


def tree_entries(repo, revision):
    entries = {}
    for row in git(repo, "ls-tree", "-rz", "--full-tree", revision).split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            mode, kind, oid = meta.split()
            if kind == b"blob" and mode in (b"100644", b"100755"):
                entries[name] = oid
    return entries


def staged_entries(repo, base, original):
    """Apply only the index delta, excluding intent-to-add and working tree bytes."""
    if git(repo, "rev-parse", "--is-bare-repository").strip() != b"false":
        raise ValueError("Staged review needs a non-bare Git repository")
    # Git's -O/dev/null cancels diff.orderFile for this invocation. The raw
    # index delta needs no presentation order or access to an external file.
    try:
        data = git(repo, "-c", "core.fsmonitor=false", "diff", "--cached", "--raw",
                   "--no-abbrev", "--no-renames", "--no-ext-diff", "--no-textconv",
                   "--no-relative", "--ignore-submodules=none", "--ita-invisible-in-index",
                   "-O/dev/null", "-z", base, "--")
    except ValueError:
        raise ReviewInputError("Cannot read staged changes. Check the index and local "
                               "objects with git diff --cached -O/dev/null --name-only.") from None
    entries = original.copy()
    fields = data.split(b"\0")
    if fields[-1] or len(fields) % 2 != 1:
        raise ValueError("Incomplete staged changes")
    for offset in range(0, len(fields) - 1, 2):
        header, name = fields[offset:offset+2]
        _, mode, _, oid, status = header.split()
        if status == b"U":
            raise ValueError("Resolve unmerged index entries before reviewing staged changes")
        if status not in (b"A", b"M", b"D", b"T"):
            raise ValueError("Unexpected staged change")
        if mode in (b"100644", b"100755"):
            entries[name] = oid
        else:
            entries.pop(name, None)
    return entries


def inventory(entries):
    """A trailing slash requires a directory with a tracked descendant."""
    ordered = None

    def tracked(name):
        nonlocal ordered
        key = name.removesuffix("/").encode("utf-8")
        if key in entries:
            return not name.endswith("/")
        if ordered is None:
            ordered = sorted(entries)
        prefix = key + b"/"
        position = bisect_left(ordered, prefix)
        return position < len(ordered) and ordered[position].startswith(prefix)

    return tracked


def snapshot_resolver():
    """Reuse component checks only inside this review's immutable private trees."""
    @lru_cache(maxsize=512)
    def resolve(root, directory, path):
        return local_path(root, Path(directory), path)

    # Path equality can fold case. Keep the exact source directory spelling.
    return lambda root, base, path: resolve(root, str(base), path)


def snapshot(repo, entries, sources, root):
    """Share raw Markdown only within this review. Each path still gets scanned."""
    root.mkdir()
    targets = {}
    for name, oid in entries.items():
        rel = markdown_path(name)
        if rel is None:
            continue
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        targets.setdefault(oid, []).append(target)

    # Keep paths, not all blob bytes. Sources are created exclusively in the
    # private temporary trees, never taken from a repository's working files.
    missing = [oid for oid in targets if oid not in sources]
    for oid, content in zip(missing, read_blobs(repo, missing), strict=True):
        target = targets[oid].pop()
        with target.open("xb") as output:
            output.write(content)
        sources[oid] = target

    for oid, paths in targets.items():
        for target in paths:
            try:
                target.hardlink_to(sources[oid])
            except (OSError, NotImplementedError):
                # Hard links can be unsupported or reach a filesystem limit.
                # Exclusive creation still rejects case collisions.
                with target.open("xb") as output, sources[oid].open("rb") as source:
                    shutil.copyfileobj(source, output)


def read_blobs(repo, oids):
    """Read ordered raw object IDs in bounded batches, with no checkout filters."""
    for start in range(0, len(oids), 32):
        batch = oids[start:start+32]
        data = git(repo, "cat-file", "--batch", data=b"".join(oid + b"\n" for oid in batch))
        offset = 0
        for oid in batch:
            end = data.index(b"\n", offset)
            fields = data[offset:end].split()
            if len(fields) != 3 or fields[:2] != [oid, b"blob"] or not fields[2].isdigit():
                raise ValueError("Missing Markdown content in local Git history")
            offset = end + 1
            stop = offset + int(fields[2])
            if data[stop:stop+1] != b"\n":
                raise ValueError("Incomplete Git object")
            yield data[offset:stop]
            offset = stop + 1
        if offset != len(data):
            raise ValueError("Unexpected Git batch output")


def add_rename_option(parser):
    parser.add_argument("--find-renames", action="store_true",
                        help="suggest unique, byte-identical Markdown moves without applying them")


def renamed_documents(before, after):
    """Map a vanished Markdown path to its only exact new counterpart, when unique."""
    def unique(entries):
        paths = {}
        for name, oid in entries.items():
            try:
                rel = markdown_path(name)
            except ValueError:
                continue
            if rel is not None:
                paths[oid] = None if oid in paths else name
        return paths

    old, new = unique(before), unique(after)
    return {name.decode("utf-8"): new[oid].decode("utf-8")
            for oid, name in old.items()
            if name and name not in after and new.get(oid) and new[oid] not in before}


def suggest_renames(report, root, before, after):
    """Keep path failures visible and check the proposed URL before displaying it."""
    missing_links = [item for item in report["introduced"]
                     if item["reason"] in ("missing", "expected Markdown file")]
    if not missing_links:
        return
    renames = renamed_documents(before, after)
    cache = {}
    for item in missing_links:
        url = urlsplit(lookup_url(item["target"]))
        path = unquote(url.path)
        source = root / item["source"]
        base = root if path.startswith("/") else source.parent
        missing, reason = local_path(root, base, path.lstrip("/"))
        if reason:
            continue
        replacement = renames.get(missing.relative_to(root).as_posix())
        if not replacement:
            continue
        if path.startswith("/"):
            target = "/" + replacement
        else:
            target = Path(os.path.relpath(root / replacement, source.parent)).as_posix()
        candidate = copyable_destination(url._replace(path=quote(target)).geturl())
        if candidate is None or problem(root, source, candidate, cache):
            continue
        if not url.fragment or cache.get(root / replacement) is not None:
            item["suggested_target"] = candidate


def review_commits(repo, base, head=None, *, merge_base=False, explain=False,
                   follow_edits=False, staged=False, bookmarks=None, find_renames=False, check_markers=False):
    repo = Path(repo).resolve()
    if not repo.is_dir() or not shutil.which("git"):
        raise ValueError("A local Git repository and Git executable are required")
    if staged and (head is not None or merge_base):
        raise ValueError("--staged cannot be combined with a head revision or --merge-base")
    # None is explicit. A mistyped or unavailable revision must never become an empty base.
    if staged and base is None:
        if bookmarks is not None:
            raise ValueError("--bookmarks requires a real base for checking saved addresses")
        first = None
    else:
        try:
            first = commit(repo, base)
        except ReviewInputError:
            raise
        except ValueError:
            hint = " Before a first commit use --staged --empty-base." if staged and base == "HEAD" else ""
            raise ReviewInputError("Cannot resolve the base commit. Check the repository, "
                                   "revision and local history." + hint) from None
    try:
        last = None if staged else commit(repo, "HEAD" if head is None else head)
    except ReviewInputError:
        raise
    except ValueError:
        raise ReviewInputError("Cannot resolve the head commit. Check the proposed revision "
                               "and local checkout history.") from None
    if merge_base:
        try:
            bases = git(repo, "merge-base", "--all", first, last).decode("ascii").splitlines()
        except ValueError:
            raise ReviewInputError("Cannot find a common ancestor. Check for unrelated branches "
                                   "or a shallow checkout. In Actions use fetch-depth: 0.") from None
        if len(bases) != 1:
            raise ReviewInputError(
                "Multiple merge bases. Run git merge-base --all <base> <head> "
                "to list them. Compare an explicit base commit with the head without --merge-base.")
        first = bases[0]
    with TemporaryDirectory(prefix="review-docs-") as temp:
        before, after = Path(temp) / "before", Path(temp) / "after"
        original = {} if first is None else tree_entries(repo, first)
        if staged:
            # Compute the empty tree ID in the repository's object format, without writing it.
            tree = first or git(repo, "hash-object", "-t", "tree", "--stdin", data=b"").decode().strip()
            revised = staged_entries(repo, tree, original)
        else:
            revised = tree_entries(repo, last)
        sources = {}
        snapshot(repo, original, sources, before)
        snapshot(repo, revised, sources, after)
        del sources
        report = review(before, after, explain=explain, follow_edits=follow_edits,
                        bookmarks=bookmarks, check_markers=check_markers, tracked_before=inventory(original),
                        tracked_after=inventory(revised), allow_empty_base=first is None,
                        resolve_path=snapshot_resolver())
        if find_renames:
            suggest_renames(report, after, original, revised)
        if first is None:
            report["base_kind"] = "empty"
        if staged:
            report["head_kind"] = "index"
        return dict(report, base_commit=first, head_commit=last)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", help="existing local branch, tag or commit")
    parser.add_argument("head", nargs="?")
    parser.add_argument("--staged", action="store_true",
                        help="review the index against a base commit (default HEAD)")
    parser.add_argument("--empty-base", action="store_true",
                        help="with --staged, check the entire index, including before a first commit")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--merge-base", action="store_true",
                        help="compare from the unique best common ancestor of base and head")
    add_report_options(parser)
    add_rename_option(parser)
    args = parser.parse_args()
    if args.empty_base and (not args.staged or args.base is not None):
        parser.error("--empty-base requires --staged without a base revision")
    if args.base is None and not args.staged:
        parser.error("provide a base revision or use --staged")
    try:
        base = "HEAD" if args.base is None and not args.empty_base else args.base
        result = review_commits(args.repo, base, args.head, staged=args.staged,
                                merge_base=args.merge_base, explain=args.explain,
                                follow_edits=args.follow_edits, bookmarks=args.bookmarks,
                                find_renames=args.find_renames, check_markers=args.check_markers)
        write_html_report(result, args.html)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    if args.format == "text":
        label = "index" if args.staged else result['head_commit'][:12]
        origin = "empty" if args.empty_base else result["base_commit"][:12]
        print(f"Reviewing {origin}..{label}")
    return report_result(result, args.format, args.fail_on)


if __name__ == "__main__":
    sys.exit(main())
