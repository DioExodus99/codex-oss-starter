"""Run the generated report in the Chrome installation on the Ubuntu CI runner."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

PROBE = """
<script>
const visible = () => document.querySelectorAll("details:not([hidden])").length;
function expect(condition, label) {
  if (!condition) throw new Error(label);
}
expect(visible() === 5, "initial");
category.value = 'missing anchor';
category.dispatchEvent(new Event('change'));
expect(visible() === 2, "category");
search.value = 'readme';
search.dispatchEvent(new Event('input'));
expect(visible() === 1, "search");
document.querySelector('details:not([hidden]) summary').click();
expect(document.querySelector('details[open] p').offsetHeight > 0, "guidance");
search.value = 'unmatched';
search.dispatchEvent(new Event('input'));
expect(!visible() && document.querySelector('#status').textContent.includes("No matches"), "empty");
document.querySelector("button").click();
expect(visible() === 5, "reset");
const pagePicker = document.querySelector('#page');
expect(pagePicker.value === 'guide.md', "most incoming pages");
expect(document.querySelectorAll('#incoming button').length === 2, "incoming sources");
document.querySelector('#outgoing button').click();
expect(pagePicker.value === 'api.md', "outgoing navigation");
expect(document.querySelector('#incoming small').textContent === 'Line 3', "source line");
document.querySelector('#outgoing button').click();
expect(document.querySelector('#impact').textContent.includes('Unscanned'), "missing page");
document.querySelector('#incoming button').click();
expect(pagePicker.value === 'api.md', "incoming navigation");
pagePicker.value = 'README.md';
pagePicker.dispatchEvent(new Event('change'));
expect(document.querySelector('#incoming').textContent === 'No direct links', "leaf");
expect(document.documentElement.scrollWidth <= innerWidth, "overflow");
expect(performance.getEntriesByType("resource").length === 0, "external resources");
document.body.dataset.passed = "yes";
</script>
"""

with TemporaryDirectory() as tmp:
    page = Path(tmp) / "demo.html"
    subprocess.run([sys.executable, ".", "dashboard", "--demo", "--output", page], check=True)
    html = page.read_text(encoding="utf-8").replace("</body>", PROBE + "</body>")
    page.write_text(html, encoding="utf-8")
    for width in (375, 1280):
        result = subprocess.run(["google-chrome", "--headless", "--disable-gpu",
                                 "--no-first-run", "--disable-background-networking",
                                 f"--user-data-dir={tmp}/profile-{width}",
                                 f"--window-size={width},850", "--dump-dom", page.as_uri()],
                                capture_output=True, text=True, check=True, timeout=40)
        if '<body data-passed="yes">' not in result.stdout:
            raise SystemExit(f"Dashboard check failed at width {width}. {result.stderr[-1200:]}")
        print(f"Dashboard controls passed at requested width {width}")
