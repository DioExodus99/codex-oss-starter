"""Build a portable Python zip application from an explicit list of project files."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from zipfile import ZipFile, ZipInfo


FILES = ("__main__.py", "check_links.py", "compare_sections.py", "demo.py",
         "review_docs.py", "review_git.py", "trace_section.py", "diagnose.py", "dashboard.py", "LICENSE")


def bundle():
    """Keep input ordering, timestamps and permissions independent of the checkout."""
    root = Path(__file__).resolve().parent
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        for name in FILES:
            path = root / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Expected a regular file: {name}")
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, path.read_bytes().replace(b"\r\n", b"\n"))
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, default=Path("docs.pyz"),
                        help="new .pyz file to create (default docs.pyz)")
    args = parser.parse_args()
    if args.output.suffix != ".pyz":
        parser.error("output must end with .pyz")
    try:
        contents = bundle()
        with args.output.open("xb") as file:
            file.write(contents)
    except FileExistsError:
        parser.error("output exists, choose a new filename")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    # Keep the builder independent of the modules it packages. Escape only
    # the display name, never the path used to create the file.
    label = "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii")
                    for c in str(args.output))
    encoding = sys.stdout.encoding or "ascii"
    label = label.encode(encoding, "backslashreplace").decode(encoding)
    print(f"{sha256(contents).hexdigest()}  {label}")


if __name__ == "__main__":
    main()
