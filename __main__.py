"""Review Markdown links offline. Run a command with --help for its options."""
import argparse
from pathlib import Path
import sys


def main():
    commands = {
        "check": "check links in one folder",
        "dashboard": "save an interactive offline HTML report",
        "diagnose": "investigate a finding with the Question Tree",
        "compare": "compare the sections of two Markdown files",
        "review": "review two documentation folders",
        "git": "review Git commits or staged changes",
        "trace": "follow one bookmark through Git history",
        "demo": "try demo --report sample.html or explore staged repairs and history",
    }
    program = Path(sys.argv[0]).name or "docs"
    parser = argparse.ArgumentParser(
        prog=program, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {key:10} {description}" for key, description in commands.items()))
    parser.add_argument("command", choices=commands)
    args = parser.parse_args(sys.argv[1:2])
    sys.argv[:2] = [f"{program} {args.command}"]
    if args.command == "demo":
        from demo import main as run
    elif args.command == "diagnose":
        from diagnose import main as run
    elif args.command == "dashboard":
        from dashboard import main as run
    elif args.command == "check":
        from check_links import main as run
    elif args.command == "compare":
        from compare_sections import main as run
    elif args.command == "review":
        from review_docs import main as run
    elif args.command == "git":
        from review_git import main as run
    else:
        from trace_section import main as run
    return run()


if __name__ == "__main__":
    sys.exit(main())
