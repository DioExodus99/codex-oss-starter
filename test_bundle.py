"""Exercise the portable application outside the source directory."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from build_tool import bundle


ROOT = Path(__file__).resolve().parent


class BundleTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.work = Path(temporary.name)
        self.archive = self.work / "my docs.pyz"
        self.archive.write_bytes(bundle())

    def invoke(self, *args, program=None):
        return subprocess.run([sys.executable, "-I", program or self.archive, *args],
                              cwd=self.work, capture_output=True, text=True, timeout=20)

    def test_explicit_manifest(self):
        with ZipFile(self.archive) as archive:
            self.assertEqual(set(archive.namelist()), {
                "__main__.py", "check_links.py", "compare_sections.py", "review_docs.py",
                "review_git.py", "trace_section.py", "demo.py", "diagnose.py", "dashboard.py", "LICENSE"})
            self.assertIsNone(archive.testzip())

    def test_default_build_and_digest(self):
        (self.work / ".env").write_text("private value")
        result = self.invoke(program=ROOT / "build_tool.py")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = (self.work / "docs.pyz").read_bytes()
        self.assertEqual(data, self.archive.read_bytes())
        self.assertEqual(result.stdout.strip(), sha256(data).hexdigest() + "  docs.pyz")
        self.assertNotIn(b"private value", data)

    def test_preserve_existing_output(self):
        self.archive.write_bytes(b"keep")
        result = self.invoke(self.archive, program=ROOT / "build_tool.py")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.archive.read_bytes(), b"keep")

    def test_reject_non_archive(self):
        result = self.invoke("sample.md", program=ROOT / "build_tool.py")
        self.assertEqual(result.returncode, 2)
        self.assertFalse((self.work / "sample.md").exists())

    def test_demo_from_folder_and_archive(self):
        result = self.invoke("demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("guide.md#server", result.stdout)
        self.assertEqual(self.invoke("demo", program=ROOT).stdout, result.stdout)

    def test_html_demo_checks_both_fixes_without_git_or_local_input(self):
        from unittest.mock import patch
        private = self.work / "index.md"
        private.write_text("[Private](secret.md)", encoding="utf-8")
        pages = []
        with patch.dict(os.environ, {"PATH": str(self.work)}):
            for program, name in ((ROOT, "source.html"), (self.archive, "portable tour.html")):
                result = self.invoke("demo", "--html", name, program=program)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(name, result.stdout)
                pages.append((self.work / name).read_text(encoding="utf-8"))
        self.assertEqual(*pages)
        page = pages[0]
        for item in ("Synthetic demo", "guide.md#setup-1", "guide.md#server",
                     "Line 6", "1 possible move", "0 possible moves", "default-src 'none'"):
            self.assertIn(item, page)
        for item in ("secret.md", str(self.work), "<script", "script-src 'unsafe-inline'"):
            self.assertNotIn(item, page)
        self.assertEqual(private.read_text(encoding="utf-8"), "[Private](secret.md)")

    def test_portable_review_demo_without_example_folders_or_git(self):
        from unittest.mock import patch
        private = self.work / "index.md"
        private.write_text("[Private](secret.md)", encoding="utf-8")
        self.assertIn("--report", self.invoke("demo", "--help").stdout)
        pages = []
        with patch.dict(os.environ, {"PATH": str(self.work)}):
            for program, name in ((ROOT, "source.html"), (self.archive, "first review.html")):
                result = self.invoke("demo", "--report", name, program=program)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("index.md:1", result.stdout)
                pages.append((self.work / name).read_text(encoding="utf-8"))
        self.assertEqual(*pages)
        page = pages[0]
        for item in ('id="results" data-demo', 'data-location="index.md:1"', "Possible moves: 1",
                     "Codex OSS Starter · Synthetic demo", "Check instead</dt><dd>Line 6",
                     "Suggested destination</dt><dd><code>guide.md#server", "Share this finding"):
            self.assertIn(item, page)
        self.assertNotIn("secret.md", page)
        self.assertNotIn(str(self.work), page)
        self.assertEqual(private.read_text(encoding="utf-8"), "[Private](secret.md)")
        # Run the next step printed in the demo with actual folders.
        for folder in ("before", "after"):
            root = self.work / folder
            root.mkdir()
            (root / "index.md").write_text("# Start")
        args = page.split("<code>python docs.pyz ", 1)[1].split("</code>", 1)[0].split()
        result = self.invoke(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        real = (self.work / "review.html").read_text(encoding="utf-8")
        self.assertIn("Folder comparison", real)
        self.assertNotIn("Which Setup opens now?", real)

    def test_report_demo_preserves_files_and_rejects_conflicting_modes(self):
        keep = self.work / "keep.html"
        keep.write_bytes(b"unchanged")
        for args in (("keep.html",), ("report.md",), ("tour.html", "--html", "game.html"),
                     ("tour.html", "--staged"), ("tour.html", "--anchors"), ("tour.html", "--history")):
            result = self.invoke("demo", "--report", *args)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(keep.read_bytes(), b"unchanged")
        self.assertEqual(set(self.work.iterdir()), {keep, self.archive})

    def test_html_demo_requires_a_fresh_html_path_and_compatible_mode(self):
        keep = self.work / "keep.html"
        keep.write_bytes(b"leave alone")
        for target in (keep, self.work / "tour.md", self.work / "absent" / "tour.html"):
            result = self.invoke("demo", "--html", target)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(keep.read_bytes(), b"leave alone")
        self.assertFalse((self.work / "tour.md").exists())
        for mode in ("--anchors", "--history"):
            self.assertEqual(self.invoke("demo", mode, "--html", "new.html").returncode, 2)
        self.assertFalse((self.work / "new.html").exists())

    def test_anchor_demo_without_git_preserves_caller_files(self):
        from unittest.mock import patch
        readme = self.work / "README.md"
        readme.write_text("[Private](secret.md)", encoding="utf-8")
        with patch.dict(os.environ, {"PATH": str(self.work)}):
            archive = self.invoke("demo", "--anchors")
            source = self.invoke("demo", "--anchors", program=ROOT)
        for result in (archive, source):
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(source.stdout, archive.stdout)
        self.assertEqual(archive.stdout.splitlines()[1:8], [
            "File check: 0 problems.",
            "Section check: 3 missing anchors.",
            "  README.md:1: missing anchor: #install",
            "  README.md:2: missing anchor: #install",
            "  SECURITY.md:1: missing anchor: README.md#install",
            "After fixing both README links: 1 left in SECURITY.md:1.",
            "After fixing the cross-file link: 0 problems.",
        ])
        self.assertEqual(readme.read_text(encoding="utf-8"), "[Private](secret.md)")
        self.assertEqual(set(self.work.iterdir()), {self.archive, readme})

    def test_examples_guide_setup_swap(self):
        examples = ROOT / "examples"
        result = self.invoke("review", examples / "before", examples / "after",
                             "--explain", "--fail-on", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("index.md:3: check guide.md#setup (review #setup-1)", result.stdout)
        self.assertIn("New problems: 0. No longer reported: 0. Possible retargets: 1.", result.stdout)

    def test_readme_quickstart_reports_problems_and_moves_independently(self):
        # Never run arbitrary README text. Check the published command against reviewed arguments.
        args = ["review", "examples/before", "examples/after", "--explain",
                "--fail-on", "never", "--html", "changes.html"]
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("~~~sh\npython . " + " ".join(args) + "\n~~~", readme)
        examples = self.work / "examples"
        for version in ("before", "after"):
            shutil.copytree(ROOT / "examples" / version, examples / version)
        output = self.work / "changes.html"
        # All four cases exit zero with --fail-on never. A move can coexist with a broken link.
        for problems, moves in ((0, 1), (0, 0), (1, 1), (1, 0)):
            with self.subTest(problems=problems, moves=moves):
                output.unlink(missing_ok=True)
                source = "after" if moves else "before"
                shutil.copyfile(ROOT / "examples" / source / "guide.md", examples / "after/guide.md")
                shutil.copyfile(ROOT / "examples/after/index.md", examples / "after/index.md")
                if problems:
                    with (examples / "after/index.md").open("a", encoding="utf-8") as index:
                        index.write("\n[Missing](missing.md)\n")

                result = self.invoke(*args, program=ROOT)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"New problems: {problems}.", result.stdout)
                self.assertIn(f"Possible retargets: {moves}.", result.stdout)
                html = output.read_text(encoding="utf-8")
                self.assertIn(f"New problems: {problems}", html)
                self.assertIn(f"Possible moves: {moves}", html)

    def test_review_html_from_archive_with_bookmarks(self):
        examples = ROOT / "examples"
        report = self.invoke("review", examples / "before", examples / "after",
                             "--bookmarks", examples / "bookmarks.txt", "--explain",
                             "--html", "report.html", "--fail-on", "new")
        self.assertEqual(report.returncode, 0, report.stderr)
        html = (self.work / "report.html").read_text(encoding="utf-8")
        self.assertIn("Saved bookmarks checked <b>1</b>", html)
        self.assertEqual(html.count('data-reason="possible section move"'), 2)
        self.assertIn("&lt;bookmarks&gt;", html)

    @unittest.skipUnless(shutil.which("git"), "Git required")
    def test_history_example_in_folder_and_archive(self):
        before = sorted(self.work.iterdir())
        archive = self.invoke("demo", "--history")
        self.assertEqual(archive.returncode, 0, archive.stderr)
        self.assertIn("The guide moves to manual.md", archive.stdout)
        self.assertIn("Commits to review: 3. Final status: same.", archive.stdout)
        self.assertIn("conflict (2)", archive.stdout)
        self.assertEqual(self.invoke("demo", "--history", program=ROOT).stdout, archive.stdout)
        self.assertEqual(before, sorted(self.work.iterdir()))

    def test_history_requires_git_but_folder_example_does_not(self):
        from unittest.mock import patch
        with patch.dict(os.environ, {"PATH": str(self.work)}):
            result = self.invoke("demo", "--history")
            self.assertEqual(result.returncode, 2)
            self.assertIn("History demo needs Git", result.stderr)
            self.assertEqual(self.invoke("demo").returncode, 0)

    @unittest.skipUnless(shutil.which("git"), "Git required")
    def test_staged_demo_preserves_callers_index_and_folder(self):
        from unittest.mock import patch
        index = self.work / "alternate-index"
        index.write_bytes(b"untouched")
        with patch.dict(os.environ, {"GIT_INDEX_FILE": str(index)}):
            archive = self.invoke("demo", "--staged")
            source = self.invoke("demo", "--staged", program=ROOT)
        self.assertEqual(archive.returncode, 0, archive.stderr)
        self.assertEqual(source.stdout, archive.stdout)
        self.assertEqual(archive.stdout.count("New problems: 1. Possible moves: 1."), 2)
        self.assertIn("New problems: 0. Possible moves: 1.", archive.stdout)
        self.assertIn("New problems: 0. Possible moves: 0. Stage the guide", archive.stdout)
        options = "--repo ../my-project --staged --find-renames --check-markers"
        self.assertIn("python review_git.py " + options, archive.stdout)
        self.assertIn("python docs.pyz git " + options, archive.stdout)
        self.assertEqual(index.read_bytes(), b"untouched")
        self.assertEqual(set(self.work.iterdir()), {self.archive, index})

    @unittest.skipUnless(shutil.which("git"), "Git required")
    def test_staged_html_replays_the_same_checks_outside_the_checkout(self):
        from unittest.mock import patch
        from re import findall

        index = self.work / "my-index"
        index.write_bytes(b"keep")
        (self.work / "guide.md").write_text("[Private](secret.md)")
        pages = []
        with patch.dict(os.environ, {"GIT_INDEX_FILE": str(index)}):
            for program, name in ((ROOT, "source.html"), (self.archive, "staged tour.html")):
                result = self.invoke("demo", "--staged", "--html", name, program=program)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(name, result.stdout)
                page = (self.work / name).read_text(encoding="utf-8")
                self.assertEqual(findall(r"<td>(\d+)</td><td>(\d+)</td>", page),
                                 findall(r"New problems: (\d+)\. Possible moves: (\d+)\.", result.stdout))
                pages.append(page)
        self.assertEqual(*pages)
        self.assertEqual(page.count('<tr><th scope="row">'), 5)
        self.assertIn("help%20desk.md#faq", page)
        self.assertEqual(findall(r"<code>([^<]*)</code>", page)[:6],
                         ["help.md#faq", "Connect the client.", "help%20desk.md#faq",
                          "Connect the client.", "help%20desk.md#faq", "Start the server."])
        self.assertIn("python docs.pyz git --repo", page)
        self.assertIn("script-src 'none'", page)
        for private in ("<script", str(self.work), "secret.md"):
            self.assertNotIn(private, page)
        self.assertEqual(index.read_bytes(), b"keep")
        self.assertEqual((self.work / "guide.md").read_text(), "[Private](secret.md)")
        existing = self.invoke("demo", "--html", "source.html", "--staged")
        self.assertEqual(existing.returncode, 2)
        self.assertIn("already exists", existing.stderr)
        self.assertNotIn("needs Git", existing.stderr)
        self.assertEqual((self.work / "source.html").read_text(encoding="utf-8"), page)

    def test_demo_mode_selection(self):
        from unittest.mock import patch
        for left, right in (("--history", "--staged"), ("--anchors", "--staged"),
                            ("--anchors", "--history")):
            self.assertEqual(self.invoke("demo", left, right).returncode, 2)
        with patch.dict(os.environ, {"PATH": str(self.work)}):
            result = self.invoke("demo", "--staged")
            self.assertEqual(result.returncode, 2)
            self.assertIn("Staged demo needs Git", result.stderr)
            result = self.invoke("demo", "--staged", "--html", "missing.html")
            self.assertEqual(result.returncode, 2)
            self.assertIn("Staged demo needs Git", result.stderr)
            self.assertFalse((self.work / "missing.html").exists())

    def test_bad_commands(self):
        for args in ((), ("unknown",), ("demo", "--unexpected")):
            self.assertEqual(self.invoke(*args).returncode, 2)

    def test_broken_link_json(self):
        (self.work / "index.md").write_text("[Read](gone.md)")
        result = self.invoke("check", ".", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["problems"], 1)

    def test_compare_and_review(self):
        before = ROOT / "examples" / "original"
        after = ROOT / "examples" / "edited"
        result = self.invoke("compare", before / "guide.md", after / "guide.md", "--follow-edits")
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 unchanged lines", result.stdout)
        result = self.invoke("review", before, after, "--follow-edits", "--fail-on", "new")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("review #setup-1", result.stdout)

    @unittest.skipUnless(shutil.which("git"), "Git required")
    def test_git_commands_from_archive(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=Example", "-c", "user.email=test@example.invalid",
                            "-c", "commit.gpgsign=false", *args], cwd=self.work, check=True,
                           capture_output=True)
        git("init")
        for version in ("before", "after"):
            for name in ("index.md", "guide.md"):
                shutil.copyfile(ROOT / "examples" / version / name, self.work / name)
            git("add", "index.md", "guide.md")
            git("commit", "-m", version)
        for command in (("git", "HEAD~1"), ("trace", "guide.md", "setup", "HEAD~1")):
            result = self.invoke(*command)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("#setup-1", result.stdout)


if __name__ == "__main__":
    unittest.main()
