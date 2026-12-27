"""Try offline examples of missing anchors, a section move, staged repairs or bookmark history."""
import argparse
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from review_docs import review


SERVER = """## Setup

<a name="server"></a>
Start the server."""

CLIENT = """## Setup

<a name="client"></a>
Connect the client."""


def demonstrate():
    with TemporaryDirectory() as directory:
        before, after = (Path(directory) / name for name in ("before", "after"))
        original = "[Start the server](guide.md#setup)"
        for root in (before, after):
            root.mkdir()
            (root / "index.md").write_text(original, encoding="utf-8")
        (before / "guide.md").write_text(SERVER + "\n\n" + CLIENT, encoding="utf-8")
        edited = SERVER.replace("Start the server.", "Launch the updated server.")
        (after / "guide.md").write_text(CLIENT + "\n\n" + edited, encoding="utf-8")
        first = review(before, after)
        warnings = first["possible_retargets"]
        if first["current_problems"] or len(warnings) != 1:
            raise RuntimeError("Expected one redirected link and no broken addresses")
        name = warnings[0]["suggested_anchor"]
        if name != "server":
            raise RuntimeError("The suggestion must follow the server instructions")
        repaired = f"[Start the server](guide.md#{name})"
        (after / "index.md").write_text(repaired, encoding="utf-8")
        second = review(before, after)
        if second["current_problems"] or second["possible_retargets"]:
            raise RuntimeError("Expected a clean result after repairing the demonstration")
        return original, repaired


def show_anchors():
    """Reproduce a renamed heading with two local links and one incoming link."""
    from check_links import Finding, scan

    readme = "[Install](#install)\n[Get started](#install)\n\n## Install\n"
    security = "See [installation](README.md#install).\n"
    incoming = Finding("SECURITY.md", 1, "missing anchor", "README.md#install")
    local = [Finding("README.md", line, "missing anchor", "#install") for line in (1, 2)]

    with TemporaryDirectory() as directory:
        root = Path(directory)

        def check(stage, expected, *, anchors=True):
            count, findings = scan(root, anchors=anchors)
            if count != 2 or findings != expected:
                raise RuntimeError(f"Unexpected findings during {stage}")
            return findings

        home, policy = root / "README.md", root / "SECURITY.md"
        home.write_text(readme, encoding="utf-8")
        policy.write_text(security, encoding="utf-8")
        check("initial scan", [])
        renamed = readme.replace("## Install", "## Quick install")
        home.write_text(renamed, encoding="utf-8")
        files = check("file check", [], anchors=False)
        broken = check("section check", [*local, incoming])
        home.write_text(renamed.replace("#install", "#quick-install"), encoding="utf-8")
        partial = check("README repair", [incoming])
        policy.write_text(security.replace("#install", "#quick-install"), encoding="utf-8")
        fixed = check("cross-file repair", [])

    print("Install became Quick install. Three links still point to #install.")
    print(f"File check: {len(files)} problems.")
    print(f"Section check: {len(broken)} missing anchors.")
    for item in broken:
        print(" ", item.message())
    remaining = partial[0]
    print(f"After fixing both README links: 1 left in {remaining.source}:{remaining.line}.")
    print(f"After fixing the cross-file link: {len(fixed)} problems.")
    print("The new destination is #quick-install. Use --anchors to check your own docs.")


def history_example():
    """Build six synthetic commits in an isolated bare repository and trace a saved link."""
    from trace_section import trace

    original = SERVER + "\n\n" + CLIENT
    server_marker, server_text = SERVER.rsplit("\n", 1)
    client_marker, client_text = CLIENT.rsplit("\n", 1)
    misplaced = f"{server_marker}\n{client_text}\n\n{client_marker}\n{server_text}"
    stream = bytearray()
    files = [("guide.md", original), ("guide.md", misplaced), ("notes.txt", "Unrelated"),
             ("guide.md", original), ("manual.md", original), ("guide.md", original)]
    for i, (path, text) in enumerate(files):
        data = text.encode("utf-8")
        stream.extend((f"commit refs/heads/demo\n"
                       f"committer Demo <demo@example.invalid> {1700000000 + i} +0000\n"
                       f"data 4\nstep\n").encode())
        if i >= 4:
            stream.extend(f"D {files[i-1][0]}\n".encode())
        stream.extend(f"M 100644 inline {path}\ndata {len(data)}\n".encode() + data + b"\n\n")

    env = {key: val for key, val in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="")
    with TemporaryDirectory() as temp:
        repo = Path(temp) / "demo.git"
        subprocess.run(["git", "init", "--bare", "--template=", "-q", repo],
                       env=env, capture_output=True, check=True)
        subprocess.run(["git", "-C", repo, "fast-import", "--quiet"], input=stream,
                       env=env, capture_output=True, check=True)
        result = trace(repo, "guide.md", "server", "refs/heads/demo~5", "refs/heads/demo",
                       summary=True, find_renames=True)
    events = result["events"]
    if ([e["status"] for e in events] != ["same", "conflict", "same", "unavailable", "same"]
            or events[1].get("matched_anchor") != "client"
            or events[3].get("suggested_document") != "manual.md"
            or result["summary"]["review_commits"] != 3):
        raise RuntimeError("Unexpected result in the bookmark demonstration")
    return result


def show_history():
    from trace_section import format_summary

    result = history_example()
    print("A reader saved guide.md#server. The first and last versions both work.")
    print("1. The server instructions start under the server marker.")
    print("2. Someone swaps the instructions but leaves both markers in place.")
    print("3. An unrelated edit leaves the reader looking at client instructions.")
    print("4. The writer restores the correct instructions.")
    print(f"5. The guide moves to {result['events'][3]['suggested_document']}.")
    print("6. The original path returns. The bookmark works again.\n")
    print(format_summary(result, markdown=False))


def staged_example():
    """Stage two mistakes, leave repairs in an editor and check the index at each step."""
    from review_git import review_commits

    env = {key: val for key, val in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="",
               GIT_AUTHOR_NAME="Demo", GIT_AUTHOR_EMAIL="demo@example.invalid",
               GIT_COMMITTER_NAME="Demo", GIT_COMMITTER_EMAIL="demo@example.invalid")
    with TemporaryDirectory() as temp:
        repo = Path(temp)

        def git(*args):
            subprocess.run(["git", "-C", str(repo), *args], env=env, check=True, capture_output=True)

        def inspect(base="HEAD"):
            index = repo / ".git" / "index"
            previous = index.read_bytes()
            report = review_commits(repo, base, staged=True, check_markers=True, find_renames=True)
            if previous != index.read_bytes():
                raise RuntimeError("The reviewer changed the demonstration index")
            return report

        git("init", "-q", "--template=")
        home, guide = repo / "index.md", repo / "guide.md"
        original = SERVER + "\n\n" + CLIENT
        home.write_text("[Server](guide.md#server) [Help](help.md#faq)", encoding="utf-8")
        guide.write_text(original, encoding="utf-8")
        (repo / "help.md").write_text("# FAQ\nCommon questions.", encoding="utf-8")
        git("add", "index.md", "guide.md", "help.md")
        initial = inspect(None)
        git("commit", "-qm", "Working links")
        git("mv", "help.md", "help desk.md")
        guide.write_text(SERVER.rsplit("\n", 1)[0] + "\nConnect the client.\n\n"
                         + CLIENT.rsplit("\n", 1)[0] + "\nStart the server.", encoding="utf-8")
        git("add", "guide.md")
        broken = inspect()
        # Repair both files without staging either repair.
        home.write_text("[Server](guide.md#server) [Help](help%20desk.md#faq)", encoding="utf-8")
        guide.write_text(original, encoding="utf-8")
        editor = inspect()
        git("add", "index.md")
        partial = inspect()
        git("add", "guide.md")
        fixed = inspect()
        reports = [initial, broken, editor, partial, fixed]
        scores = [(len(r["introduced"]), len(r["possible_retargets"])) for r in reports]
        if (scores != [(0, 0), (1, 1), (1, 1), (0, 1), (0, 0)] or broken != editor
                or broken["introduced"][0].get("suggested_target") != "help%20desk.md#faq"
                or partial["possible_retargets"][0]["evidence"]["match"] != "marker_conflict"):
            raise RuntimeError("Unexpected staged review result")
        return scores


def show_staged():
    scores = staged_example()
    steps = ("Check the first staged files against an empty tree.",
             "Rename help.md and swap the instructions under two markers.",
             "Fix both in the editor. Leave the repairs unstaged.",
             "Stage the help%20desk.md#faq link repair.",
             "Stage the guide with server instructions back under #server.")
    print("Temporary repository. Each row checks the staged files.")
    for step, (problems, moves) in zip(steps, scores, strict=True):
        print(f"New problems: {problems}. Possible moves: {moves}. {step}")
    options = "--repo ../my-project --staged --find-renames --check-markers"
    print("Choose one command and replace ../my-project with your Git checkout.")
    print("From the source folder: python review_git.py", options)
    print("Beside the portable file: python docs.pyz git", options)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--anchors", action="store_true",
                       help="find links left behind when a heading changes")
    modes.add_argument("--staged", action="store_true",
                       help="compare staged problems with repairs saved only in the editor")
    modes.add_argument("--history", action="store_true",
                        help="trace a recovered bookmark across six temporary Git commits")
    args = parser.parse_args()
    if args.anchors:
        try:
            return show_anchors()
        except (OSError, RuntimeError) as exc:
            parser.error(f"Anchor demo failed. {exc}")
    if args.staged:
        try:
            return show_staged()
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            parser.error(f"Staged demo needs Git and a writable temporary directory. {exc}")
    if args.history:
        try:
            return show_history()
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            parser.error(f"History demo needs Git and a writable temporary directory. {exc}")
    original, repaired = demonstrate()
    print("1. Two sections called Setup describe the server and the client.")
    print(f"   {original}")
    print("2. Swap the sections and edit the server instructions.")
    print("   The address still works, but it now opens the client instructions.")
    print("3. Follow the permanent name that moved with the server instructions.")
    print(f"   {repaired}")
    print("4. The new link passes both the path check and the section review.")


if __name__ == "__main__":
    main()
