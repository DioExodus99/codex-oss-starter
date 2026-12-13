"""A self-contained example of a link that works but changes meaning."""
from pathlib import Path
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


def main():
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
