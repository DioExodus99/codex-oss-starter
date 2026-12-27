"""Emulate the runner's files and Git history locally without a GitHub token."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_git


ROOT = Path(__file__).resolve().parent


@unittest.skipUnless(shutil.which("git"), "Git required")
class ActionTests(unittest.TestCase):
    setUp = test_git.GitReviewTests.setUp
    run_git = test_git.GitReviewTests.run_git
    save = test_git.GitReviewTests.save
    write = test_git.GitReviewTests.write
    cli = test_git.GitReviewTests.cli

    def invoke(self, *, policy="new", edits="false", base=None, head="HEAD", shell=False,
               bookmarks="", markers="false", renames="false"):
        summary = self.root.parent / "job summary.md"
        output = self.root.parent / "step outputs"
        summary.write_text("Previous step\n")
        output.write_text("")
        self.summary, self.output = summary, output
        env = dict(os.environ, GITHUB_STEP_SUMMARY=str(summary), GITHUB_OUTPUT=str(output),
                   GITHUB_ACTION_PATH=str(ROOT), GITHUB_WORKSPACE=str(self.root),
                   DOC_REVIEW_MARKERS=markers, DOC_REVIEW_RENAMES=renames,
                   DOC_REVIEW_BOOKMARKS=bookmarks, DOC_REVIEW_BASE=base or self.first, DOC_REVIEW_POLICY=policy, DOC_REVIEW_EDITS=edits,
                   DOC_REVIEW_HEAD=self.run_git("rev-parse", head).decode().strip())
        if shell:
            lines = (ROOT / "action.yml").read_text(encoding="utf-8").splitlines()
            command, = [line.strip()[5:] for line in lines if line.strip().startswith("run: ")]
            self.assertEqual(command, 'python3 -E -s -B "$GITHUB_ACTION_PATH/review_action.py"')
            args = ["bash", "-c", command]
        else:
            args = [sys.executable, "-E", "-s", "-B", ROOT / "review_action.py"]
        return subprocess.run(args, cwd=self.root, env=env, text=True, capture_output=True, timeout=20)

    def test_advisory_move_with_summary(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.save()
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_text(), "new_problems=0\npossible_moves=1\ncleared=0\n")
        text = self.summary.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("Previous step\n## Documentation review"))
        self.assertIn("review #setup-1", text)
        self.assertIn("same section body on line 3", text)
        self.assertIn("Earlier problems still present: 1.", text)
        self.assertNotIn("lost.md", text)
        self.assertEqual(self.invoke(policy="all").returncode, 1)

    def test_saved_addresses_from_workflow(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.write("index.md", "[Server](guide.md#setup-1)\n[Old](lost.md)")
        self.save()
        self.assertEqual(self.invoke(policy="all").returncode, 0)
        result = self.invoke(bookmarks="guide.md#setup\n/guide.md#setup-1\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("possible_moves=2", result.stdout)
        self.assertIn("<bookmarks>:2", self.summary.read_text(encoding="utf-8"))
        self.assertNotIn("guide.md", result.stdout)
        self.assertEqual(self.invoke(policy="all", bookmarks="guide.md#setup").returncode, 1)

    def test_bookmarks_are_lines_and_must_resolve_on_base(self):
        saved = self.root / "saved.txt"
        saved.write_text("guide.md#setup")
        for invalid in (str(saved), "guide.md#unknown", "https://example.org/doc.md#go"):
            result = self.invoke(policy="never", bookmarks=invalid)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(self.output.read_text(), "")
            self.assertNotIn(invalid, result.stderr)

    def test_new_problem_and_clearance(self):
        self.write("index.md", "[new](bad.md)")
        self.save()
        result = self.invoke()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.output.read_text(), "new_problems=1\npossible_moves=0\ncleared=1\n")
        self.assertNotIn("bad.md", result.stdout)
        self.assertIn("bad.md", self.summary.read_text(encoding="utf-8"))
        self.assertEqual(self.invoke(policy="never").returncode, 0)

    def test_bad_options_and_missing_history(self):
        for invalid in ({"base": "main"}, {"policy": "warn"}, {"edits": "maybe"}, {"base": "a"*40}):
            result = self.invoke(policy="never", **invalid) if "policy" not in invalid else self.invoke(**invalid)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(self.output.read_text(), "")

    def test_diagnostics_name_the_step_without_repeating_input(self):
        for options, hint in ((dict(markers="secret"), "check-markers"),
                              (dict(renames="secret"), "find-renames"),
                              (dict(base="a" * 40), "base commit"),
                              (dict(bookmarks="guide.md#setup\nsecret.md#server"), "Bookmark line 2"),
                              (dict(bookmarks="secret.md#%ff"), "valid UTF-8 address")):
            with self.subTest(options=options):
                result = self.invoke(policy="never", **options)
                self.assertEqual(result.returncode, 2)
                self.assertIn(hint, result.stderr)
                self.assertNotIn("secret", result.stderr)
                self.assertNotIn("a" * 40, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertEqual(self.output.read_text(), "")
                self.assertEqual(self.summary.read_text(), "Previous step\n")

    def test_no_common_history_gives_checkout_hint(self):
        self.run_git("checkout", "-q", "--orphan", "unrelated")
        self.write("index.md", "# New root")
        self.save()
        result = self.invoke(policy="never")
        self.assertEqual(result.returncode, 2)
        self.assertIn("fetch-depth: 0", result.stderr)
        self.assertEqual(self.output.read_text(), "")

    def test_missing_docs_identifies_side(self):
        self.run_git("rm", "-q", "index.md", "guide.md")
        self.save()
        result = self.invoke(policy="never")
        self.assertEqual(result.returncode, 2)
        self.assertIn("proposed version", result.stderr)
        self.assertNotIn(str(self.root), result.stderr)

    def test_merge_base_excludes_base_branch_fix(self):
        self.write("lost.md", "Fixed on base")
        base = self.save()
        self.run_git("checkout", "-q", "--detach", self.first)
        self.write("extra.md", "Other topic")
        self.save()
        self.assertEqual(self.invoke(base=base).returncode, 0)
        self.assertIn("new_problems=0", self.output.read_text())
        self.assertIn(self.first[:12], self.summary.read_text(encoding="utf-8"))

    def test_checkout_default_is_scoped_to_checkout(self):
        for name in ("review-advisory.yml", "review-with-hints.yml", "review-workflow.yml"):
            with self.subTest(name=name):
                workflow = (ROOT / "examples" / name).read_text(encoding="utf-8")
                checkout = workflow.split("      - uses: actions/checkout@", 1)[1].split("\n      - ", 1)[0]
                self.assertIn("\n        env:\n          GIT_DEFAULT_HASH: sha1\n", checkout)
                self.assertEqual(workflow.count("GIT_DEFAULT_HASH"), 1)

    def test_review_step_contract(self):
        for name, policy in (("review-with-hints.yml", "new"), ("review-advisory.yml", "never")):
            with self.subTest(name=name):
                self.check_workflow(ROOT / "examples" / name, policy)

    def check_workflow(self, example, policy):
        lines = [s.strip() for s in example.read_text(encoding="utf-8").splitlines()
                 if s.strip() and not s.strip().startswith("#")]
        refs = [line.split("@") for line in lines if "uses:" in line]
        self.assertEqual([item[0] for item in refs], ["- uses: actions/checkout",
                                                     "uses: DioExodus99/codex-oss-starter"])
        for _, revision in refs:
            self.assertRegex(revision.split()[0], r"^[0-9a-f]{40}$")
        self.assertIn(refs[1][1], (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("ref: ${{ github.event.pull_request.head.sha }}", lines)
        for line in ("'on': pull_request", "contents: read", "fetch-depth: 0",
                     "persist-credentials: false", f"fail-on: '{policy}'", "check-markers: 'true'",
                     "find-renames: 'true'", "base: ${{ github.event.pull_request.base.sha }}",
                     "head: ${{ github.event.pull_request.head.sha }}"):
            self.assertIn(line, lines)

    @unittest.skipUnless(all(shutil.which(cmd) for cmd in ("git", "bash", "python3")),
                         "Git, Bash and Python required")
    def test_mixed_review_matches_the_preview(self):
        for version in ("markers-before", "markers-after"):
            text = (ROOT / "examples" / version / "index.md").read_text(encoding="utf-8")
            self.write("marker.md", text)
            if version == "markers-before":
                base = self.save()
            else:
                self.run_git("mv", "guide.md", "new guide.md")
                head = self.save()
        result = self.invoke(shell=True, base=base, markers="true", renames="true")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "new_problems=1 possible_moves=1 cleared=0\n")
        expected = self.cli("--merge-base", base, head, "--format", "markdown", "--explain",
                            "--fail-on", "new", "--check-markers", "--find-renames")
        self.assertEqual(expected.returncode, 1, expected.stderr)
        self.assertIn("review new%20guide.md#setup", expected.stdout)
        self.assertIn("marker conflict", expected.stdout)
        self.assertEqual(self.summary.read_text(encoding="utf-8"), "Previous step\n" + expected.stdout)
        advisory = self.invoke(shell=True, policy="never", base=base, markers="true", renames="true")
        self.assertEqual(advisory.returncode, 0, advisory.stderr)
        self.assertEqual(advisory.stdout, result.stdout)
        self.assertEqual(self.summary.read_text(encoding="utf-8"), "Previous step\n" + expected.stdout)

    def test_optional_workflow_inputs(self):
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for key, name in (("MARKERS", "check-markers"), ("RENAMES", "find-renames")):
            block = action.split(f"  {name}:\n", 1)[1].splitlines()[:3]
            self.assertIn("    default: 'false'", block)
            self.assertIn("    required: false", block)
            self.assertIn("DOC_REVIEW_" + key + ": ${{ inputs." + name + " }}", action)
        for invalid in (dict(markers="yes"), dict(renames="1")):
            result = self.invoke(policy="never", **invalid)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(self.output.read_text(), "")

    def test_marker_conflict_with_saved_bookmark(self):
        def guide(version):
            text = (ROOT / "examples" / version / "index.md").read_text(encoding="utf-8")
            self.write("guide.md", text.split("\n", 1)[1])
        guide("markers-before")
        base = self.save()
        guide("markers-after")
        self.save()
        args = dict(base=base, bookmarks="guide.md#server")
        self.assertEqual(self.invoke(**args, policy="all").returncode, 0)
        result = self.invoke(**args, markers="True")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("possible_moves=2", result.stdout)
        self.assertNotIn("server", result.stdout)
        summary = self.summary.read_text(encoding="utf-8")
        self.assertIn("index.md:1: check guide.md#setup (review #setup-1)", summary)
        self.assertIn("<bookmarks>:1: check guide.md#server (review #client)", summary)
        self.assertIn("marker conflict", summary)
        self.assertIn("move the marker back", summary)
        self.assertEqual(self.invoke(**args, markers="true", policy="all").returncode, 1)

    def test_rename_hint_keeps_link_failure(self):
        self.run_git("mv", "guide.md", "new #1.md")
        self.save()
        self.assertEqual(self.invoke().returncode, 1)
        self.assertNotIn("identical Markdown file", self.summary.read_text())
        result = self.invoke(renames="true")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("new_problems=1", result.stdout)
        self.assertNotIn("new%20", result.stdout)
        self.assertIn("new%20%231.md#setup", self.summary.read_text(encoding="utf-8"))
        self.assertEqual(self.invoke(renames="true", policy="never").returncode, 0)

    def test_opt_in_edits(self):
        guide = "# Setup\nStart the server.\nCheck the logs now."
        self.write("guide.md", guide)
        base = self.save()
        self.write("guide.md", "# Setup\nClient\n" + guide + "\nOne more line.")
        self.save()
        self.assertEqual(self.invoke(base=base, policy="all").returncode, 0)
        self.assertEqual(self.invoke(base=base, policy="all", edits="true").returncode, 1)
        self.assertIn("2 unchanged lines", self.summary.read_text(encoding="utf-8"))

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("python3"),
                         "Bash and python3 required for action shell")
    def test_action_shell_with_unrelated_checkout_module(self):
        self.write("review_git.py", 'raise Exception("wrong module")')
        self.write("note.md", "[go](guide.md#setup)")
        self.save()
        result = self.invoke(shell=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "new_problems=0 possible_moves=0 cleared=0\n")


if __name__ == "__main__":
    unittest.main()
