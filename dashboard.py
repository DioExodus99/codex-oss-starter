"""Create a self-contained, offline HTML report of Markdown link findings."""
import argparse
from collections import Counter
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from check_links import scan


HINTS = {
    "missing": "Check the spelling and capitalization of the path. If the file moved, update the link relative to its source.",
    "missing anchor": "Open the destination page and compare the heading with the fragment. Use the diagnose command for similar IDs.",
    "ambiguous anchor": "Look for duplicate HTML IDs or a marker that shares a heading ID. Choose a unique destination.",
    "outside root": "Check the scan root and the number of parent directories in the path.",
    "symlink path": "Use a direct path within the project. The checker skips symbolic links.",
    "invalid path": "Check the path syntax and percent encoding.",
    "invalid UTF-8": "Verify the file encoding before saving a UTF-8 copy.",
}


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Documentation review · Codex OSS Starter</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f8;color:#172940;font:16px/1.55 system-ui,sans-serif}
main{width:min(960px,92%);margin:4vh auto}header{background:#142941;color:white;border-radius:18px;padding:clamp(20px,4vw,40px)}
.brand{color:#88e5cf;letter-spacing:.14em;text-transform:uppercase;font-size:12px;font-weight:700}
h1{font-size:clamp(26px,5vw,40px);letter-spacing:-.04em;margin:12px 0 24px;line-height:1.1}
.stats{display:flex;gap:8%;border-top:1px solid #496077;padding-top:18px;color:#cfdfed;font-size:14px}
strong{display:block;color:white;font-size:28px}h2{font-size:20px;margin:24px 0 10px}
form{display:flex;gap:10px;flex-wrap:wrap}input,select,button{border:1px solid #b7c4cf;border-radius:9px;background:white;
padding:11px 14px;font:inherit;color:inherit;min-width:0;max-width:100%}input{flex:1 1 260px}button{background:#096454;color:white;cursor:pointer}
:focus-visible{outline:3px solid #2885ce;outline-offset:2px}
details{background:white;border:1px solid #dce2e9;border-radius:12px;margin-bottom:10px;overflow-wrap:anywhere}
summary{cursor:pointer;padding:16px;font-weight:600}summary::marker{color:#087968}
.tag{display:inline-block;background:#fff0db;color:#813806;padding:3px 10px;border-radius:7px;font-size:14px;margin-right:12px}
code{display:block;margin:6px 0 0 20px;color:#455c76;white-space:pre-wrap;font-weight:400}
details p{margin:0;padding:16px 24px;background:#edf7f5;border-radius:0 0 12px 12px}
#status,footer{color:#4b6177;font-size:14px}footer{margin-top:28px}
@media(max-width:600px){.tag{display:block;width:fit-content;margin:4px 0}summary{list-style:none}code{margin-left:0}}
</style></head><body><main>
<header><div class="brand">Codex OSS Starter · $mode</div><h1>Documentation review</h1>
<div class="stats"><div><strong>$files</strong>Markdown files</div><div><strong>$issues</strong>Findings</div>
<div><strong>$sources</strong>Affected sources</div></div></header>
$body
<footer>Offline snapshot · Local links and anchors only. Review paths and targets before sharing this file.</footer>
</main></body></html>"""


SCRIPT = """
<script>
const rows = [...document.querySelectorAll('details')];
const search = document.querySelector('input'), category = document.querySelector('select');
function filterRows() {
  const query = search.value.trim().toLowerCase();
  let shown = 0;
  for (const row of rows) {
    row.hidden = (category.value && row.dataset.reason !== category.value) ||
      !row.querySelector('summary').textContent.toLowerCase().includes(query);
    if (!row.hidden) shown++;
  }
  document.querySelector('#status').textContent = shown ?
    shown + ' of ' + rows.length + ' findings. Expand a row for repair guidance.' :
    'No matches. Clear the filters to see all findings.';
}
search.addEventListener('input', filterRows);
category.addEventListener('change', filterRows);
document.querySelector('button').addEventListener('click', () => {
  search.value = category.value = '';
  filterRows();
  search.focus();
});
filterRows();
</script>"""


def finding_row(item):
    reason = escape(item.reason)
    location = escape(item.source) + (f" · line {item.line}" if item.line else "")
    target = f"<code>{escape(item.target)}</code>" if item.target else ""
    hint = HINTS.get(item.reason, "Check access to this source and rescan the folder.")
    return (f'<details data-reason="{reason}"><summary><span class="tag">{reason}</span> '
            f'{location}{target}</summary><p>{hint}</p></details>')


def render(count, findings, demo=False):
    from string import Template

    if findings:
        kinds = Counter(item.reason for item in findings)
        options = "".join(f'<option value="{escape(k)}">{escape(k)} ({n})</option>'
                          for k, n in sorted(kinds.items()))
        body = f"""<h2>Explore findings</h2>
<form onsubmit="return false">
<input type="search" aria-label="Search findings" placeholder="Search files or targets">
<select aria-label="Filter by issue"><option value="">All issue types</option>{options}</select>
<button type="button">Reset</button></form>
<p id="status" role="status">Expand a row for repair guidance.</p>
""" + "\n".join(map(finding_row, findings)) + SCRIPT
    elif count:
        body = "<h2>No local link or anchor problems found</h2>"
    else:
        body = "<h2>No Markdown files found</h2><p>Check the folder and scan again.</p>"
    return Template(PAGE).substitute(mode="Synthetic demo" if demo else "Local scan",
                                     files=count, issues=len(findings), body=body,
                                     sources=len({item.source for item in findings}))


def sample():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for name, content in {
            "README.md": "[Install](guide.md#install)\n[Diagram](images/setup.svg)",
            "guide.md": "## Quick install\n\n[Reference](api.md#config)",
            "api.md": '## Config\n\n<a id="config"></a>\n\n[Examples](examples.md)',
            "changes.md": "[Start](guide.md#first-steps)",
        }.items():
            (root / name).write_text(content, encoding="utf-8")
        return scan(root, anchors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--demo", action="store_true", help="scan temporary sample documents")
    parser.add_argument("--output", type=Path, required=True, help="a new .html file")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("choose a new .html file")
    if args.demo == (args.folder is not None):
        parser.error("provide either a folder or --demo")
    if not args.demo and not args.folder.is_dir():
        parser.error("expected a directory")
    count, findings = sample() if args.demo else scan(args.folder, anchors=True)
    page = render(count, findings, args.demo)
    try:
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(page)
    except OSError as exc:
        parser.error(str(exc))
    print(f"Markdown files: {count}. Findings: {len(findings)}.")
    return 0 if args.demo else int(not count or bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
