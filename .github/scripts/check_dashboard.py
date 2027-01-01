"""Run the generated report in the Chrome installation on the Ubuntu CI runner."""
import json
from html import unescape
from pathlib import Path
import re
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory

PROBE = """
<script>
(() => {
const visible = () => document.querySelectorAll("#results details:not([hidden])").length;
function expect(condition, label) {
  if (!condition) throw new Error(label);
}
const moreResults = document.getElementById("next-results");
const prevResults = document.getElementById("previous-results");
expect(visible() === 25 && prevResults.disabled, "initial page");
moreResults.click();
expect(document.getElementById("range").textContent === "26–50 of 1001", "second page");
prevResults.click();
for (let i = 0; i < 40; i++) moreResults.click();
expect(visible() === 1 && moreResults.disabled, "last finding");
search.value = "unique-final-link";
search.dispatchEvent(new Event("input"));
expect(visible() === 1 && document.querySelector("#results summary").textContent.includes("unique-final-link"), "search all pages");
document.querySelector('#results summary').click();
expect(document.querySelectorAll('#results .share-finding').length === 1, 'one button after filtering last page');
document.querySelector('#results .share-finding').click();
expect(document.getElementById('markdown').value.includes('last.md:1001'), 'share a later page');
document.getElementById('close-share').click();
search.value = '  readme.MD:1  ';
search.dispatchEvent(new Event('input'));
expect(visible() === 1 && document.querySelector('#results summary').textContent.includes('guide.md#install'),
       'terminal location finds line 1 but not line 10');
search.value = "";

category.value = 'missing anchor';
category.dispatchEvent(new Event('change'));
expect(visible() === 2, "category");
const repairable = document.getElementById('repairable');
repairable.checked = true;
repairable.dispatchEvent(new Event('change'));
expect(visible() === 1, "suggested repairs only");
for (const term of ['#QUICK-install', 'Quick install']) {
  search.value = term;
  search.dispatchEvent(new Event('input'));
  expect(visible() === 1 && document.querySelector('#results summary').textContent.includes('README.md'),
         'search closed repair preview by ' + term);
}
for (const term of ['line 1guide.md', 'installQuick', 'verify its text']) {
  search.value = term;
  search.dispatchEvent(new Event('input'));
  expect(!visible(), 'ignore joined fields and generic guidance: ' + term);
}
repairable.checked = false;
repairable.dispatchEvent(new Event('change'));
search.value = 'readme';
search.dispatchEvent(new Event('input'));
expect(visible() === 1, "search");
document.querySelector('#results details:not([hidden]) summary').click();
expect(document.querySelector('details[open] p').offsetHeight > 0, "guidance");
const preview = document.querySelector('details[open] .preview');
expect(preview.querySelector('dd:first-of-type code').textContent === 'guide.md#install', 'before');
expect(preview.querySelector('dd:last-child code').textContent === 'guide.md#quick-install', 'after');
preview.querySelector('.select-destination').click();
expect(window.getSelection().toString() === 'guide.md#quick-install', 'select only the suggested URL');
document.querySelector('#results .share-finding').click();
const note = document.getElementById('markdown').value;
expect(note.startsWith('**Synthetic demo') && note.includes('README.md:1') && note.includes('Target: guide.md#install') &&
       note.includes('Suggested destination: guide.md#quick-install') &&
       !note.includes('Quick install') && !note.includes('Select destination'), 'one repair without heading text');
document.getElementById('close-share').click();
expect(document.querySelectorAll('.preview').length === 1, 'no speculative alternatives');
search.value = 'unmatched';
search.dispatchEvent(new Event('input'));
expect(!visible() && document.querySelector('#status').textContent.includes("No matches"), "empty");
document.getElementById("reset-findings").click();
expect(visible() === 25 && prevResults.disabled, "reset");
expect(document.querySelector('details[open] .preview'), 'preserve expansion');
const pagePicker = document.querySelector('#page');
const list = document.getElementById('page-matches');
const typePath = value => {
  pagePicker.value = value;
  pagePicker.dispatchEvent(new Event('input'));
};
const press = key => pagePicker.dispatchEvent(new KeyboardEvent('keydown', {key}));
expect(pagePicker.value === 'guide.md', "most incoming pages");
expect(document.querySelectorAll('#page-matches button').length === 0, 'bounded page chooser starts empty');
press('ArrowDown');
expect(!list.hidden && list.children.length === 20 &&
       list.firstChild.getAttribute('aria-selected') === 'true', 'browse without a filename');
document.querySelector('#map-title').click();
expect(list.hidden && pagePicker.value === 'guide.md', 'outside click closes browse list');
typePath('');
press('Enter');
expect(!list.hidden && list.children.length === 20 && !pagePicker.value, 'clear to browse without navigating');
press('Tab');
expect(list.hidden && pagePicker.value === 'guide.md', 'cancel empty search');
const unlinked = document.getElementById('unlinked');
const noIncoming = document.getElementById('unlinked-list');
expect(!unlinked.hidden && document.getElementById('unlinked-count').textContent === '10003' &&
       !noIncoming.childElementCount, 'count scanned pages with no incoming links, defer buttons');
unlinked.open = true;
unlinked.dispatchEvent(new Event('toggle'));
expect(noIncoming.childElementCount === 20 && noIncoming.firstChild.textContent === 'README.md',
       'show entry points and isolated pages');
document.querySelector('#unlinked-pager button:last-child').click();
const isolated = noIncoming.firstChild;
expect(isolated.textContent === 'archive/page-00019.md', 'next unlinked pages');
isolated.click();
expect(pagePicker.value === isolated.textContent &&
       document.querySelector('#outgoing').textContent === 'No direct links', 'inspect isolated page');
document.querySelector('#back').click();
expect(pagePicker.value === 'guide.md' && noIncoming.firstChild === isolated, 'back preserves page list');
document.querySelector('#unlinked-pager button').click();
expect(noIncoming.firstChild.textContent === 'README.md', 'previous unlinked pages');
unlinked.open = false;
typePath('gui');
press('Enter');
expect(pagePicker.value === 'guide.md' && list.hidden && document.getElementById('back').disabled,
       'choosing current page restores its path without a history entry');
typePath('gUId');
list.firstChild.click();
expect(pagePicker.value === 'guide.md' && list.hidden, 'same page by pointer');
typePath('no-such-document');
press('Enter');
expect(list.textContent.includes('No matching pages'), 'no accidental visit');
press('Escape');
expect(pagePicker.value === 'guide.md' && list.hidden, 'cancel search');
expect(document.querySelectorAll('#incoming button').length === 2, "incoming sources");
document.querySelector('#outgoing button').click();
expect(pagePicker.value === 'api.md', "outgoing navigation");
expect(document.querySelector('#incoming small').textContent === 'Line 3', "source line");
document.querySelector('#outgoing button').click();
expect(document.querySelector('#impact').textContent.includes('Unscanned'), "missing page");
document.querySelector('#incoming button').click();
expect(pagePicker.value === 'api.md', "incoming navigation");
pagePicker.value = 'README';
pagePicker.dispatchEvent(new Event('input'));
expect(document.querySelector('#page-matches button').textContent === 'README.md', 'page search');
pagePicker.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter'}));
expect(document.querySelector('#incoming').textContent === 'No direct links', "leaf");
pagePicker.value = 'hub.md';
pagePicker.dispatchEvent(new Event('input'));
pagePicker.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter'}));
const outgoing = document.querySelector('#outgoing');
const nextPage = document.querySelector('#outgoing-pager button:last-child');
const height = document.querySelector('.flow').offsetHeight;
expect(outgoing.children.length === 20, 'bounded render');
nextPage.click();
expect(outgoing.firstChild.textContent.startsWith('leaf-20.md'), 'second page');
outgoing.scrollTop = 150;
const before = outgoing.scrollTop;
expect(before > 0, 'scrollable');
window.scrollTo(0, document.body.scrollHeight);
const topBefore = window.scrollY;
outgoing.children[3].click();
expect(pagePicker.value === 'leaf-23.md', 'follow large list');
expect(document.querySelector('.flow').offsetHeight === height, 'stable height');
expect(window.scrollY === topBefore, 'no viewport jump');
document.querySelector('#back').click();
expect(pagePicker.value === 'hub.md' && outgoing.scrollTop === before, 'restore scroll');
expect(outgoing.firstChild.textContent.startsWith('leaf-20.md'), 'restore page');
for (let i = 0; i < 49; i++) nextPage.click();
expect(outgoing.children.length === 1 && nextPage.disabled, 'partial final page');
document.querySelector('#outgoing-pager button').click();
expect(outgoing.children.length === 20, 'previous page');
typePath('archive/page-09');
expect(list.children.length === 20, 'bounded large-project matches');
expect(document.getElementById('page-help').textContent.includes('first 20 matches'),
       'large-project search explains match limit');
const viewTop = window.scrollY;
press('ArrowUp');
expect(list.lastChild.getAttribute('aria-selected') === 'true' && list.scrollTop > 0 &&
       window.scrollY === viewTop, 'keyboard scroll stays inside matches');
typePath('page-09');
expect(!pagePicker.hasAttribute('aria-activedescendant') && !list.scrollTop, 'reset selection on input');
press('ArrowDown');
press('ArrowDown');
const selected = document.getElementById(pagePicker.getAttribute('aria-activedescendant'));
expect(selected.textContent === 'archive/page-09001.md' && list.querySelectorAll('[aria-selected=true]').length === 1,
       'keyboard selects the second partial match');
press('Enter');
expect(pagePicker.value === 'archive/page-09001.md' && list.hidden, 'open keyboard selection');
document.getElementById('back').click();
expect(pagePicker.value === 'hub.md', 'return from keyboard selection');
typePath('archive/page-09999.md');
expect(!document.getElementById('page-help').textContent.includes('first 20 matches'),
       'narrow search restores keyboard help');
press('Enter');
expect(pagePicker.value === 'archive/page-09999.md', 'open exact page search');
document.querySelector('#back').click();
expect(pagePicker.value === 'hub.md', 'search navigation joins history');
expect(document.documentElement.scrollWidth <= innerWidth, "overflow");
expect(performance.getEntriesByType("resource").length === 0, "external resources");
document.body.dataset.passed = "yes";
})();
</script>
"""

COMPARISON_PROBE = r"""
<script>
(() => {
  const select = document.querySelector('select');
  const input = document.querySelector('input');
  const rows = () => document.querySelectorAll('#results details');
  if (rows().length !== 3) throw new Error('comparison findings');
  const tip = document.getElementById(input.getAttribute('aria-describedby'));
  if (!tip?.textContent.includes('file:line (link 2)')) throw new Error('link search guidance');
  const suggestions = document.getElementById('repairable');
  suggestions.checked = true;
  suggestions.dispatchEvent(new Event('change'));
  if (rows().length !== 2 || Array.from(rows()).some(row => row.dataset.reason !== 'possible section move'))
    throw new Error('comparison suggestion filter');
  select.value = 'missing';
  select.dispatchEvent(new Event('change'));
  if (rows().length) throw new Error('suggestion and reason intersection');
  select.value = 'possible section move';
  select.dispatchEvent(new Event('change'));
  if (rows().length !== 2) throw new Error('comparison filter');
  const proposed = 'API%20guide.md?v=2&lang=en#setup-1';
  function find(term, expected) {
    input.value = term;
    input.dispatchEvent(new Event('input'));
    if (rows().length !== expected) throw new Error('comparison search: ' + term);
  }
  for (const term of ['API%20guide.md', 'API guide.md', '#setup-1', 'index.md:1']) find(term, 2);
  find('index.md:1 (link 10)', 0);
  find('  INDEX.md:1 (LINK 2)  ', 1);
  if (rows()[0].querySelector('summary').dataset.position !== '2') throw new Error('wrong link');
  find(proposed, 1);
  document.querySelector('#results summary').click();
  const destination = document.querySelector('#results .select-destination');
  destination.focus();
  if (document.activeElement !== destination) throw new Error('destination not keyboard accessible');
  destination.click();
  if (window.getSelection().toString() !== proposed) throw new Error('path or query lost');
  const lines = Array.from(document.querySelectorAll('.route dd'), element => element.textContent);
  if (lines.join() !== 'Line 1,Line 1,Line 5' || !document.querySelector('.route').offsetHeight)
    throw new Error('comparison heading evidence');
  const [before, now, candidate] = Array.from(document.querySelectorAll('.route div'),
                                             node => node.getBoundingClientRect());
  if (now.bottom > candidate.top || (innerWidth > 620 ? before.right > now.left : before.bottom > now.top))
    throw new Error('comparison route layout');
  const trigger = rows()[0].querySelector('.share-finding');
  trigger.click();
  const dialog = document.getElementById('share');
  const box = document.getElementById('markdown');
  if (!box.value.startsWith('**Documentation review') || !dialog.open || !box.readOnly ||
      !box.offsetHeight || dialog.scrollWidth > dialog.clientWidth ||
      !box.value.includes('index.md:1 (link 1)') || !box.value.includes('Suggested destination: ' + proposed) ||
      !box.value.includes('Now opens: Line 1') || !box.value.includes('Check instead: Line 5') ||
      box.value.includes('missing.md')) throw new Error('single move preview');
  document.getElementById('select-markdown').click();
  if (document.activeElement !== box || box.selectionStart || box.selectionEnd !== box.value.length)
    throw new Error('select Markdown');
  document.getElementById('close-share').click();
  if (dialog.open || document.activeElement !== trigger) throw new Error('return to finding');
  find(box.value.split('\n').find(line => line.startsWith('index.md:')), 1);
  if (!rows()[0].contains(trigger)) throw new Error('shared location selected another link');
  find('missing.md', 0);
  document.querySelector('#feedback summary').click();
  const counts = document.getElementById('counts');
  if (!counts.readOnly || !counts.offsetHeight) throw new Error('counts box hidden or editable');
  if (counts.value.includes('.md') || !counts.value.includes('Possible moves: 2') ||
      !counts.value.includes('- missing: 1')) throw new Error('wrong counts after filtering');
  const pick = document.getElementById('select-counts');
  pick.click();
  if (counts.selectionStart || counts.selectionEnd !== counts.value.length)
    throw new Error('selection length ' + (counts.selectionEnd - counts.selectionStart) + ' of ' + counts.value.length);
  counts.setSelectionRange(1, 2);
  pick.click();
  if (counts.selectionStart || counts.selectionEnd !== counts.value.length)
    throw new Error('select counts again with focus inside the box');
  document.querySelector('form button').click();
  if (suggestions.checked || rows().length !== 3 || !document.querySelector('details[open] .route'))
    throw new Error('comparison reset');
  window.getSelection().removeAllRanges();
  destination.click();
  if (window.getSelection().toString() !== proposed) throw new Error('select after reset');
  const broken = document.querySelector('#results [data-reason="missing"]');
  broken.querySelector('summary').click();
  broken.querySelector('.share-finding').click();
  if (!dialog.open || !box.value.includes('Target: missing.md') || box.value.includes('index.md') ||
      !box.value.includes('````text') || !box.value.includes('new```file.md:1') || !box.value.includes('\n````\n'))
    throw new Error('replace previous preview and protect Markdown fence');
  document.getElementById('close-share').click();
  if (document.documentElement.scrollWidth > innerWidth || performance.getEntriesByType('resource').length)
    throw new Error('comparison viewport or external resource');
  document.body.dataset.passed = 'yes';
})();
</script>
"""

REPORT_PROBE = """
<script>
(() => {
  const input = document.querySelector('input[type="search"]');
  input.value = 'index.md:1';
  input.dispatchEvent(new Event('input'));
  const row = document.querySelector('#results details[open]');
  if (!row || row.querySelector('.preview dd:last-child code').textContent !== 'guide.md#server' ||
      Array.from(row.querySelectorAll('.route dd'), cell => cell.textContent).join() !== 'Line 1,Line 1,Line 6')
    throw new Error('synthetic route');
  row.querySelector('.share-finding').click();
  const text = document.getElementById('markdown').value;
  if (!document.getElementById('share').open || !text.startsWith('**Synthetic demo') ||
      !text.includes('Suggested destination: guide.md#server') ||
      !document.getElementById('counts').value.includes('Synthetic demo')) throw new Error('demo labeling');
  document.getElementById('close-share').click();
  document.querySelector('.index-note summary').click();
  if (!document.querySelector('.index-note code').offsetHeight ||
      document.documentElement.scrollWidth > innerWidth || performance.getEntriesByType('resource').length)
    throw new Error('portable review instructions');
  document.body.dataset.passed = 'yes';
})();
</script>
"""

CHALLENGE_PROBE = """
<script nonce="test-only">
const visibleAnswers = () => Array.from(document.querySelectorAll('.choices article'))
                                 .filter(answer => answer.offsetHeight);
if (visibleAnswers().length) throw new Error('answer visible before choosing');
for (const [id, expected] of [['position', '1 possible move'], ['marker', '0 possible moves'],
                              ['position', '1 possible move']]) {
  const choice = document.getElementById(id);
  choice.labels[0].click();
  const shown = visibleAnswers();
  if (!choice.checked || shown.length !== 1 || shown[0].id !== choice.getAttribute('aria-controls') ||
      !shown[0].textContent.includes(expected) ||
      !shown[0].querySelector('code').textContent.includes(choice.labels[0].textContent))
    throw new Error('incorrect result for ' + id);
  if (document.documentElement.scrollWidth > innerWidth) throw new Error('challenge overflow');
}
document.querySelector('summary').click();
if (!document.querySelector('details[open] code').offsetHeight ||
    document.documentElement.scrollWidth > innerWidth || performance.getEntriesByType('resource').length)
  throw new Error('offline replay commands');
document.body.dataset.passed = 'yes';
</script>
"""

STAGED_PROBE = """
<script nonce="test-only">
const stages = [
  ['saved', 'help.md#faq', 'Connect the client.', 0],
  ['link', 'help%20desk.md#faq', 'Connect the client.', 1],
  ['both', 'help%20desk.md#faq', 'Start the server.', 2],
];
if (!document.getElementById('saved').checked) throw new Error('initial staged selection');
for (const [id, help, server, clear] of [...stages, stages[0]]) {
  const choice = document.getElementById(id);
  choice.labels[0].click();
  choice.focus();
  const shown = Array.from(document.querySelectorAll('.stage-grid article')).filter(row => row.offsetHeight);
  if (!choice.checked || document.activeElement !== choice || shown.length !== 1 ||
      shown[0].id !== choice.getAttribute('aria-controls') ||
      shown[0].querySelectorAll('.clear').length !== clear ||
      Array.from(shown[0].querySelectorAll('code'), code => code.textContent).join() !== [help, server].join())
    throw new Error('staged contents for ' + id);
  if (document.documentElement.scrollWidth > innerWidth) throw new Error('staged demo overflow');
}
for (const summary of document.querySelectorAll('summary')) summary.click();
if (document.querySelectorAll('tbody tr').length !== 5 || !document.querySelector('table').offsetHeight ||
    !document.querySelector('details code').offsetHeight || document.documentElement.scrollWidth > innerWidth ||
    performance.getEntriesByType('resource').length) throw new Error('staged replay details');
document.body.dataset.passed = 'yes';
</script>
"""

SWAP_PROBE = """
<script nonce="test-only">
const stages = ['original', 'swapped', 'repaired', 'original'];
const cards = document.querySelectorAll('article');
const cardHeight = cards[0].offsetHeight;
for (const [i, id] of stages.entries()) {
  if (i) document.querySelectorAll('label')[i % 3].click();
  const shown = Array.from(cards).filter(card => getComputedStyle(card).visibility === 'visible');
  const selected = document.querySelector('input:checked');
  if (shown.length !== 1 || shown[0].id !== id || selected.getAttribute('aria-controls') !== id ||
      shown[0].offsetHeight !== cardHeight || document.documentElement.scrollWidth > innerWidth ||
      performance.getEntriesByType('resource').length) throw new Error(id);
}
document.body.dataset.passed = 'yes';
</script>
"""


def check_in_chrome(page, name):
    # Catch script errors even if the test itself fails to parse.
    handler = """<script nonce="test-only">
    window.onerror = message => {
      document.body.dataset.failed = String(message);
      return true;
    };
    </script>"""
    html = page.read_text(encoding="utf-8").replace("<body>", "<body>" + handler, 1)
    page.write_text(html, encoding="utf-8")
    for width in (375, 1280):
        result = subprocess.run(["google-chrome", "--headless", "--disable-gpu",
                                 *(["--force-dark-mode"] if width == 375 else []),
                                 "--no-first-run", "--disable-background-networking",
                                 f"--user-data-dir={page.parent}/{page.stem}-{width}",
                                 f"--window-size={width},850", "--dump-dom", page.as_uri()],
                                capture_output=True, text=True, check=True, timeout=40)
        if '<body data-passed="yes">' not in result.stdout:
            failure = re.search(r'<body[^>]*data-failed="([^"]*)"', result.stdout)
            detail = unescape(failure.group(1)) if failure else "probe did not finish"
            raise SystemExit(
                f"{name} check failed at width {width}: {detail}. {result.stderr[-1200:]}")
        print(f"{name} controls passed at requested width {width}")


with TemporaryDirectory() as tmp:
    page = Path(tmp) / "demo.html"
    subprocess.run([sys.executable, ".", "dashboard", "--demo", "--output", page], check=True)
    html = page.read_text(encoding="utf-8").replace("</body>", PROBE + "</body>")
    # Extend the synthetic demo in the disposable browser fixture only.
    extra = ''.join(f'<details data-reason="missing"><summary data-location="README.md:{i}">'
                    f'issue-{i}</summary></details>' for i in range(10, 1005))
    extra += ('<details data-reason="missing"><summary data-location="last.md:1001">'
              'last.md<code>unique-final-link</code></summary><p><span class="hint">Check the path.</span></p></details>')
    boundary = html.index('</div>', html.index('<div id="results"'))
    html = html[:boundary] + extra + html[boundary:]
    # Stress the map without changing the sample findings or the shipped report.
    start = html.index('id="network">') + len('id="network">')
    end = html.index('</script>', start)
    graph = json.loads(html[start:end])
    graph["pages"].append("hub.md")
    for i in range(1001):
        leaf = f"leaf-{i}.md"
        graph["pages"].append(leaf)
        graph["links"].append(["hub.md", leaf, i + 1])
    for i in range(10000):
        graph["pages"].append(f"archive/page-{i:05}.md")
    html = html[:start] + json.dumps(graph) + html[end:]
    page.write_text(html, encoding="utf-8")
    check_in_chrome(page, "Dashboard")

    # Exercise both kinds of change without touching the checked-in examples.
    before = copytree("examples/before", Path(tmp) / "before")
    after = copytree("examples/after", Path(tmp) / "after")
    for folder in (before, after):
        (folder / "guide.md").rename(folder / "API guide.md")
        (folder / "index.md").write_text(
            "[Go](API%20guide.md?v=2&lang=en#setup) [Client](API%20guide.md#setup-1)", encoding="utf-8")
    (after / "new```file.md").write_text("[broken](missing.md)", encoding="utf-8")
    page = Path(tmp) / "changes.html"
    subprocess.run([sys.executable, ".", "review", before, after, "--explain",
                    "--fail-on", "never", "--html", page], check=True)
    html = page.read_text(encoding="utf-8").replace("</body>", COMPARISON_PROBE + "</body>")
    page.write_text(html, encoding="utf-8")
    check_in_chrome(page, "Comparison")

    page = Path(tmp) / "report.html"
    subprocess.run([sys.executable, ".", "demo", "--report", page], check=True)
    html = page.read_text(encoding="utf-8").replace("</body>", REPORT_PROBE + "</body>")
    page.write_text(html, encoding="utf-8")
    check_in_chrome(page, "Review demo")

    for name, flags, probe in (("Repair challenge", [], CHALLENGE_PROBE),
                               ("Staged demo", ["--staged"], STAGED_PROBE)):
        page = Path(tmp) / (name + ".html")
        subprocess.run([sys.executable, ".", "demo", *flags, "--html", page], check=True)
        html = page.read_text(encoding="utf-8").replace("script-src 'none'", "script-src 'nonce-test-only'")
        page.write_text(html.replace("</body>", probe + "</body>"), encoding="utf-8")
        check_in_chrome(page, name)

    # Allow only the test probe in this disposable copy. The shipped example has no script.
    page = Path(tmp) / "swap.html"
    html = Path("examples/setup-swap.html").read_text(encoding="utf-8")
    html = html.replace("default-src 'none';", "default-src 'none'; script-src 'nonce-test-only';")
    page.write_text(html.replace("</body>", SWAP_PROBE + "</body>"), encoding="utf-8")
    check_in_chrome(page, "Setup swap")
