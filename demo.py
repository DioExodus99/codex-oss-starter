"""Try offline examples of missing anchors, a section move, staged repairs or bookmark history."""
import argparse
from html import escape
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from review_docs import ReviewInputError, review, write_html_page


SERVER = """## Setup

<a name="server"></a>
Start the server."""

CLIENT = """## Setup

<a name="client"></a>
Connect the client."""


def demonstrate(html=None, *, report=None):
    with TemporaryDirectory() as directory:
        before, after = (Path(directory) / name for name in ("before", "after"))
        original = "[Start the server](guide.md#setup)"
        for root in (before, after):
            root.mkdir()
            (root / "index.md").write_text(original, encoding="utf-8")
        (before / "guide.md").write_text(SERVER + "\n\n" + CLIENT, encoding="utf-8")
        edited = SERVER.replace("Start the server.", "Launch the updated server.")
        (after / "guide.md").write_text(CLIENT + "\n\n" + edited, encoding="utf-8")
        first = review(before, after, explain=html is not None or report is not None)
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
        if report is not None:
            from dashboard import render_review

            # Keep the original evidence, but only offer the fix after verifying it.
            write_html_page(render_review(first, demo=True), report)
        if html is not None:
            # Swap only the order this time, keeping the updated wording.
            (before / "guide.md").write_text(edited + "\n\n" + CLIENT, encoding="utf-8")
            page = check_second_swap(before, after, warnings[0], original, repaired)
            write_html_page(page, html)
        return original, repaired


def check_second_swap(before, after, warning, original, repaired):
    """Compare the edited guide to its original order with each candidate held fixed."""
    def replay(link):
        for folder in (after, before):
            (folder / "index.md").write_text(link, encoding="utf-8")
        result = review(after, before, explain=True)
        if result["previous_problems"] or result["current_problems"]:
            raise RuntimeError("Both addresses must resolve in both versions")
        return result["possible_retargets"]

    positional = original.replace("#setup)", "#setup-1)")
    moves = replay(positional)
    if len(moves) != 1 or replay(repaired):
        raise RuntimeError("Only the numbered link should change destinations")
    first, restored = warning["evidence"], moves[0]["evidence"]
    if (moves[0]["suggested_anchor"] != "server" or restored["match"] != "explicit_anchor"
            or restored["before_line"] != first["matched_line"]
            or restored["matched_line"] != first["before_line"]):
        raise RuntimeError("Expected the original server marker to explain the move")
    return render_challenge(original, positional, repaired, first, restored)


CHALLENGE_STYLE = """
.tour{margin:20px auto;overflow-wrap:anywhere}
.tour code{margin:0;color:inherit;white-space:pre-wrap}
.tour p{margin:6px 0 16px}
.tour .current{padding:14px 18px;border-radius:12px;background:var(--well);margin-bottom:12px}
.tour .current code{font-weight:600}
.tour .current b{font-size:13px;color:var(--muted)}
.tour .route{border-radius:12px}
.tour .route div{display:block}
.tour .route dt{font-size:12px;letter-spacing:.04em;text-transform:uppercase}
.tour .route dd{margin-top:6px;font:600 17px/1.4 system-ui,sans-serif}
.tour fieldset{border:none;padding:0;margin:24px 0;min-width:0}
.tour legend{font-size:21px;font-weight:700;letter-spacing:-.025em;padding:0}
.choices{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;position:relative}
.choices input{position:absolute;opacity:0;width:1px;height:1px}
.choices label{cursor:pointer;background:var(--surface);color:var(--accent);padding:14px;
  border:1px solid var(--control);border-radius:10px;font:600 16px/1.4 ui-monospace,monospace}
.choices label:hover{background:var(--well)}
.choices label::after{content:"→";float:right}
.choices input:focus-visible+label{outline:3px solid var(--focus);outline-offset:2px}
.choices input:checked+label{color:var(--surface);background:var(--accent);border-color:var(--accent)}
.choices article{display:none;grid-column:1/-1;padding:18px;border-radius:12px}
#position:checked~#drift{display:block;background:var(--alert);color:var(--amber)}
#marker:checked~#stable{display:block;background:var(--soft);color:var(--ink)}
.choices article code{padding:8px 12px;background:var(--surface);color:var(--text);border-radius:6px}
.tour details{padding:0 16px 12px}
.tour details summary{padding:12px 0 0}
.tour details code{padding:8px 0;color:var(--muted);user-select:all}
@media(max-width:620px){.choices{grid-template-columns:minmax(0,1fr)}.choices label{padding:12px}}
"""


def render_challenge(original, positional, repaired, first, restored):
    """Only the built-in example prints section text. Ordinary reviews retain line numbers."""
    from dashboard import report_page

    body = f"""<section class="tour">
<h2>The address works. Where did the server go?</h2>
<p>Two sections share the heading “Setup”. An editor swaps them and updates the server instructions.</p>
<div class="current"><b>index.md · line 1</b><code>{escape(original)}</code></div>
<dl class="route">
<div><dt>Before · Line {first['before_line']}</dt><dd>Start the server.</dd></div>
<div><dt>Now opens · Line {first['landing_line']}</dt><dd>Connect the client.</dd></div>
<div><dt>Server moved · Line {first['matched_line']}</dt><dd>Launch the updated server.</dd></div>
</dl>
<fieldset><legend>Pick a repair. Then swap the sections back.</legend>
<p>Both links reach the server now. Choose one to see what happens when the original order returns.</p>
<div class="choices">
<input type="radio" name="repair" id="position" aria-controls="drift" aria-describedby="drift">
<label for="position">guide.md#setup-1</label>
<input type="radio" name="repair" id="marker" aria-controls="stable" aria-describedby="stable">
<label for="marker">guide.md#server</label>
<article id="drift"><strong>Client instructions · 1 possible move</strong>
<p>The numbered link still opens the second Setup on line {restored['landing_line']}.
The server is back on line {restored['matched_line']}. Try the named link.</p>
<code>{escape(positional)}</code></article>
<article id="stable"><strong>Server instructions · 0 possible moves</strong>
<p>The unique marker <b>&lt;a name="server"&gt;&lt;/a&gt;</b> moved with the server text.
Keep them together when editing the guide.</p>
<code>{escape(repaired)}</code></article>
</div></fieldset>
<details><summary>Reproduce these results</summary>
<p>The reviewer checked both links in temporary sample guides when it built this file.
Your choice reveals those results offline. No project files were scanned.</p>
From the current source folder<code>python . demo --html replay.html</code>
With a freshly built portable archive<code>python docs.pyz demo --html replay.html</code>
<a href="https://github.com/DioExodus99/codex-oss-starter#readme" rel="noreferrer">Get the project on GitHub</a>
</details></section>"""
    return report_page("Synthetic demo", [("Sections", 2), ("Broken links", 0), ("Repairs to try", 2)],
                       body, title="Which link survives the next edit?", scripts=False, extra_style=CHALLENGE_STYLE)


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


STAGE_STYLE = """
.stage{margin-top:20px;overflow-wrap:anywhere}
.stage code{margin:0;color:inherit;user-select:all}
.stage fieldset{padding:0;border:none;min-width:0;margin:24px 0 18px}
.stage legend{font-size:21px;font-weight:700;letter-spacing:-.025em;padding:0 0 12px}
.stage-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;position:relative}
.stage-grid input{position:absolute;opacity:0;width:1px;height:1px}
.stage-grid label{border:1px solid var(--control);border-radius:10px;background:var(--surface);
  padding:12px 16px;font-weight:600;cursor:pointer;text-align:center}
.stage-grid label:hover{background:var(--well)}
.stage-grid input:focus-visible+label{outline:3px solid var(--focus);outline-offset:2px}
.stage-grid input:checked+label{color:var(--surface);background:var(--accent);border-color:var(--accent)}
.stage-grid input:checked+label::before{content:"✓ ";font-weight:700}
.stage-grid article{display:none;grid-column:1/-1;grid-template-columns:repeat(2,minmax(0,1fr));
  background:radial-gradient(#8295af26 1px,transparent 1px) 0 0 / 16px 16px,#101b2d;color:white;
  border-radius:14px;padding:20px;gap:14px;margin-top:4px}
#saved:checked~#index-saved,#link:checked~#index-link,#both:checked~#index-both{display:grid}
.stage-grid h3,.stage-grid p{grid-column:1/-1;margin:0}
.stage-grid h3{font-size:18px}
.stage-grid p{color:#dae8fa;min-height:3em}
.stage-grid div{border-radius:10px;border:1px solid #b8754e;background:#352825;color:#ffc095;padding:14px}
.stage-grid div.clear{background:#103634;color:#8af2d4;border-color:#37967f}
.stage-grid strong{display:block;font-size:14px;margin-bottom:6px}
.stage-grid code{font-size:16px;color:white}
.stage details{padding:0 16px 12px}
.stage summary{padding:12px 0 0}
.stage details code{margin:10px 0 0;padding:10px 12px;border-radius:8px;background:var(--well)}
.stage table{width:100%;border-collapse:collapse;margin-top:10px}
.stage th,.stage td{padding:8px;text-align:left;border-top:1px solid var(--line)}
.stage td{font-variant-numeric:tabular-nums;text-align:center}
@media(max-width:620px){
  .stage-grid,.stage-grid article{grid-template-columns:minmax(0,1fr)}
  .stage-grid label{padding:9px;text-align:left}
  .stage-grid article{padding:14px;gap:10px}
  .stage table{font-size:14px}.stage td,.stage th{padding:6px 3px}
}
"""


def render_staged(scores, snapshots):
    """Replay the verified index snapshots without Git or scripts in the browser."""
    from dashboard import report_page

    choices = (
        ("saved", "Save only", "Git would still commit a broken help link. The server link opens client instructions."),
        ("link", "Stage index.md", "The help link works, but #server still opens client instructions. Stage the guide too."),
        ("both", "Stage both files", "Both fixes would ship. The server link opens the right instructions again."),
    )
    controls, panels = [], []
    for choice, score, snapshot in zip(choices, scores[2:], snapshots, strict=True):
        key, label, note = choice
        problems, moves = score
        help_link, server = snapshot
        checked = " checked" if key == "saved" else ""
        controls.append(
            f'<input type="radio" name="stage" id="{key}" aria-controls="index-{key}" '
            f'aria-describedby="index-{key}"{checked}><label for="{key}">{label}</label>')
        panels.append(f"""<article id="index-{key}">
<h3>New problems · {problems} &nbsp; Possible moves · {moves}</h3>
<div class="{'warning' if problems else 'clear'}">
<strong>index.md · Help link · {'Missing' if problems else 'Found'}</strong><code>{escape(help_link)}</code></div>
<div class="{'warning' if moves else 'clear'}">
<strong>guide.md · #server · {'Check' if moves else 'Restored'}</strong><code>{escape(server)}</code></div>
<p>{note}</p></article>""")

    steps = ("First staged files", "Rename and swap", "Save both fixes", "Stage index.md", "Stage both files")
    rows = "".join(f'<tr><th scope="row">{step}</th><td>{problems}</td><td>{moves}</td></tr>'
                   for step, (problems, moves) in zip(steps, scores, strict=True))
    body = f"""<section class="stage">
<h2>Two fixes saved. What would ship?</h2>
<p>A teammate staged a rename from <b>help.md</b> to <b>help desk.md</b> and swapped the server and client
instructions. In your editor you fixed the help link and restored the instructions under <b>#server</b>.</p>
<p>Switch between snapshots of a temporary Git repository. Your own files stay untouched.</p>
<fieldset><legend>Which fixes will you stage?</legend>
<div class="stage-grid">{''.join(controls)}{''.join(panels)}</div></fieldset>
<details><summary>Compare all five checks</summary>
<table aria-label="Staged review results"><thead><tr><th scope="col">Step</th><th scope="col">New problems</th>
<th scope="col">Possible moves</th></tr></thead><tbody>{rows}</tbody></table></details>
<details><summary>Try it in your project</summary>
<p>Run one command from the tool folder, replacing <b>../my-project</b> with your checkout.
Use a fresh report name. The reviewer reads staged files and leaves your index unchanged.</p>
<code>python . git --repo ../my-project --staged --find-renames --check-markers --html review.html</code>
<code>python docs.pyz git --repo ../my-project --staged --find-renames --check-markers --html review.html</code>
</details></section>"""
    stats = [("Index checks", len(scores)), ("Files to fix", 2), ("Choices", len(choices))]
    return report_page("Synthetic Git demo", stats, body, title="Saved or staged?",
                       scripts=False, extra_style=STAGE_STYLE)


def staged_example(html=None):
    """Stage two mistakes, leave repairs in an editor and check the index at each step."""
    from check_links import targets
    from review_git import review_commits

    env = {key: val for key, val in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="",
               GIT_AUTHOR_NAME="Demo", GIT_AUTHOR_EMAIL="demo@example.invalid",
               GIT_COMMITTER_NAME="Demo", GIT_COMMITTER_EMAIL="demo@example.invalid")
    with TemporaryDirectory() as temp:
        repo = Path(temp)
        snapshots = []

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), *args], env=env, check=True,
                                  capture_output=True).stdout

        def inspect(base="HEAD", *, capture=False):
            index = repo / ".git" / "index"
            previous = index.read_bytes()
            report = review_commits(repo, base, staged=True, check_markers=True, find_renames=True)
            if previous != index.read_bytes():
                raise RuntimeError("The reviewer changed the demonstration index")
            if html is not None and capture:
                # Read only the two staged fixtures, even when both editor copies are fixed.
                links = git("show", ":index.md").decode("utf-8").splitlines()
                _, (_, help_link) = targets(links)
                guide_lines = git("show", ":guide.md").decode("utf-8").splitlines()
                marker = guide_lines.index('<a name="server"></a>')
                snapshots.append((help_link, guide_lines[marker + 1]))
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
        editor = inspect(capture=True)
        git("add", "index.md")
        partial = inspect(capture=True)
        git("add", "guide.md")
        fixed = inspect(capture=True)
        reports = [initial, broken, editor, partial, fixed]
        scores = [(len(r["introduced"]), len(r["possible_retargets"])) for r in reports]
        if (scores != [(0, 0), (1, 1), (1, 1), (0, 1), (0, 0)] or broken != editor
                or broken["introduced"][0].get("suggested_target") != "help%20desk.md#faq"
                or partial["possible_retargets"][0]["evidence"]["match"] != "marker_conflict"):
            raise RuntimeError("Unexpected staged review result")
        if html is not None:
            write_html_page(render_staged(scores, snapshots), html)
        return scores


def show_staged(html=None):
    scores = staged_example(html)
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
    if html is not None:
        print(f"Compare staged snapshots in {json.dumps(str(html))}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    parser.add_argument("--html", type=Path, metavar="FILE",
                        help="save a new offline .html demo of a second swap or --staged repairs")
    modes.add_argument("--report", type=Path, metavar="FILE",
                       help="try the interactive comparison in a new .html file without project folders or Git")
    modes.add_argument("--anchors", action="store_true",
                       help="find links left behind when a heading changes")
    modes.add_argument("--staged", action="store_true",
                       help="compare staged problems with repairs saved only in the editor")
    modes.add_argument("--history", action="store_true",
                        help="trace a recovered bookmark across six temporary Git commits")
    args = parser.parse_args()
    if args.html is not None and args.report is not None:
        parser.error("Choose --report for the interactive review or --html for the repair challenge.")
    if args.html is not None and (args.anchors or args.history):
        parser.error("--html supports the default and --staged demos only")
    if args.anchors:
        try:
            return show_anchors()
        except (OSError, RuntimeError) as exc:
            parser.error(f"Anchor demo failed. {exc}")
    if args.staged:
        try:
            return show_staged(args.html)
        except ReviewInputError as exc:
            parser.error(str(exc))
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            parser.error(f"Staged demo needs Git and a writable temporary directory. {exc}")
    if args.history:
        try:
            return show_history()
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            parser.error(f"History demo needs Git and a writable temporary directory. {exc}")
    try:
        original, repaired = demonstrate(args.html, report=args.report)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(f"Section demo failed. {exc}")
    print("1. Two sections called Setup describe the server and the client.")
    print(f"   {original}")
    print("2. Swap the sections and edit the server instructions.")
    print("   The address still works, but it now opens the client instructions.")
    print("3. Follow the permanent name that moved with the server instructions.")
    print(f"   {repaired}")
    print("4. The new link passes both the path check and the section review.")
    if args.html is not None:
        print(f"Try both repairs after a second swap in {json.dumps(str(args.html))}.")
    if args.report is not None:
        print(f"Open {json.dumps(str(args.report))} to review the original warning at index.md:1.")


if __name__ == "__main__":
    main()
