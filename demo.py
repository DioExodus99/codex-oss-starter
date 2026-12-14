"""A self-contained example of a link that works but changes meaning."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true",
                        help="trace a recovered bookmark across six temporary Git commits")
    args = parser.parse_args()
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
