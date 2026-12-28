"""Review an isolated Git index in the presence of unrelated working tree edits."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

import test_git
from review_git import review_commits


@unittest.skipUnless(shutil.which("git"), "Git required")
class StagedTests(unittest.TestCase):
    setUp = test_git.GitReviewTests.setUp
    run_git = test_git.GitReviewTests.run_git
    save = test_git.GitReviewTests.save
    write = test_git.GitReviewTests.write
    cli = test_git.GitReviewTests.cli

    def stage(self, name, text):
        self.write(name, text)
        self.run_git("add", "--", name)

    def test_staged_duplicate_above_old_link_uses_index_line(self):
        self.stage("index.md", "[New](lost.md)\n\n[Old](lost.md)")
        self.write("index.md", "[Old](lost.md)\n\n[New](lost.md)")
        result = self.cli("--staged", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["introduced"], [
            dict(source="index.md", line=1, reason="missing", target="lost.md")])

    def test_staged_duplicate_attributes_neither_hide_nor_invent_a_destination(self):
        self.stage("index.md", "[Start](guide.md#setup) [Old](guide.md#old)")
        self.stage("guide.md", '## Setup\n\n<a id="current" id="setup" name="legacy" name="old"></a>')
        self.write("guide.md", '## Setup\n\n<a id="current" name="old"></a>')
        result = review_commits(self.root, self.first, staged=True)
        self.assertEqual(result["introduced"], [
            dict(source="index.md", line=1, reason="missing anchor", target="guide.md#old")])
        self.run_git("add", "guide.md")
        self.assertEqual(review_commits(self.root, self.first, staged=True)["introduced"], [])

    def test_staged_query_parameter_keeps_its_heading_id(self):
        self.stage("guide.md", "## Search ?q=blue&copy=1")
        self.stage("index.md", "[Find](guide.md#search-qbluecopy1)")
        self.write("guide.md", "## Search ?q=blue&not=1")
        self.assertEqual(review_commits(self.root, self.first, staged=True)["introduced"], [])
        self.run_git("add", "guide.md")
        issue, = review_commits(self.root, self.first, staged=True)["introduced"]
        self.assertEqual((issue["target"], issue["reason"]), ("guide.md#search-qbluecopy1", "missing anchor"))

    def test_staged_heading_needs_the_list_indentation(self):
        self.stage("guide.md", "10. Setup\n    ---\n    Server")
        self.write("guide.md", "10. Setup\n---\nServer")
        self.assertEqual(review_commits(self.root, self.first, staged=True)["introduced"], [])
        self.run_git("add", "guide.md")
        finding, = review_commits(self.root, self.first, staged=True)["introduced"]
        self.assertEqual((finding["target"], finding["reason"]), ("guide.md#setup", "missing anchor"))

    def test_staged_navigation_row_keeps_only_the_stale_link(self):
        row = "[Server](guide.md#setup{}) | [Client](guide.md#setup{})"
        self.write("index.md", row.format("", "-1"))
        self.save()
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.stage("index.md", row.format("-1", "-1"))
        self.write("index.md", row.format("-1", ""))
        result = self.cli("--staged", "--format", "json", "--explain")
        self.assertEqual(result.returncode, 1, result.stderr)
        warning, = json.loads(result.stdout)["possible_retargets"]
        self.assertEqual(warning["suggested_anchor"], "setup")
        self.run_git("add", "index.md")
        self.assertEqual(self.cli("--staged").returncode, 0)

    def test_staged_menu_resolves_references_from_the_index(self):
        page = "[Server](guide.md#setup{}) | [Client][cli]\n\n[cli]: guide.md#setup{}"
        self.write("index.md", page.format("", "-1"))
        base = self.save()
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.stage("index.md", page.format("-1", "-1"))
        self.write("index.md", page.format("-1", ""))
        warning, = review_commits(self.root, base, staged=True)["possible_retargets"]
        self.assertEqual((warning["line"], warning["link_position"], warning["suggested_anchor"]),
                         (1, 2, "setup"))
        self.run_git("add", "index.md")
        self.assertEqual(review_commits(self.root, base, staged=True)["possible_retargets"], [])

    def test_staged_code_links_use_the_index_for_each_repair(self):
        row = "[`serve()`](guide.md#setup{}) | [`stop()`](guide.md#setup{})"
        self.write("index.md", row.format("", "-1"))
        base = self.save()
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.stage("index.md", row.format("", ""))
        self.write("index.md", row.format("-1", ""))
        warning, = review_commits(self.root, base, staged=True)["possible_retargets"]
        self.assertEqual((warning["link_position"], warning["suggested_anchor"]), (1, "setup-1"))
        self.run_git("add", "index.md")
        self.assertEqual(review_commits(self.root, base, staged=True)["possible_retargets"], [])

    def test_staged_api_menu_checks_titles_and_ignores_unstaged_fixes(self):
        row = '[C++](<guide.md#setup{}> "Server") | [C#](<guide.md#setup{}> "Client")'
        self.write("index.md", row.format("", "-1"))
        base = self.save()
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.stage("index.md", row.format("-1", "-1"))
        self.write("index.md", row.format("-1", ""))
        result = review_commits(self.root, base, staged=True)
        warning, = result["possible_retargets"]
        self.assertEqual((warning["link_position"], warning["suggested_anchor"]), (2, "setup"))
        self.run_git("add", "index.md")
        self.assertEqual(review_commits(self.root, base, staged=True)["possible_retargets"], [])

    def test_staged_move_and_unstaged_repair(self):
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.write("index.md", "[Server](guide.md#setup-1)")
        self.write("unsaved.md", "[hidden](absent.md)")
        before = (self.root / ".git" / "index").read_bytes()
        path = self.root.parent / "staged.html"
        result = self.cli("--staged", "--format", "json", "--html", path)
        self.assertEqual(result.returncode, 1, result.stderr)
        page = path.read_text(encoding="utf-8")
        self.assertIn("guide.md#setup-1</code>", page)
        self.assertIn("git diff --cached", page)
        self.assertIn("git diff</code>", page)
        self.assertIn("unstaged", page)
        self.assertNotIn("unsaved.md", page)
        data = json.loads(result.stdout)
        self.assertEqual(data["base_commit"], self.first)
        self.assertIsNone(data["head_commit"])
        self.assertEqual(data["head_kind"], "index")
        self.assertEqual(data["after_files"], 2)
        self.assertEqual(data["introduced"], [])
        self.assertEqual(data["possible_retargets"][0]["suggested_anchor"], "setup-1")
        self.assertEqual((self.root / ".git" / "index").read_bytes(), before)
        self.assertEqual((self.root / "index.md").read_text(), "[Server](guide.md#setup-1)")
        self.assertEqual(self.run_git("rev-parse", "HEAD").decode().strip(), self.first)

    def test_staged_menu_spans_two_documents(self):
        row = "[Server](guide.md#setup{}) [API](api.md#start) [Client](guide.md#setup{})"
        self.write("api.md", "# Start\nQuick start")
        self.write("index.md", row.format("", "-1"))
        base = self.save()
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.stage("index.md", row.format("-1", "-1"))
        self.write("index.md", row.format("-1", ""))
        staged = review_commits(self.root, base, staged=True)
        warning, = staged["possible_retargets"]
        self.assertEqual((warning["link_position"], warning["suggested_anchor"]), (3, "setup"))
        self.run_git("commit", "-qm", "Partial repair")
        self.assertEqual(review_commits(self.root, base)["possible_retargets"], [warning])

    def test_staged_repair_after_removing_a_repeated_menu(self):
        first = "[Start](guide.md#setup) | [Stop](guide.md#setup-1)"
        second = "[Start](guide.md#setup-1) | [Stop](guide.md#setup)"
        self.write("index.md", f"## Server\n{first}\n## Client\n{second}")
        self.save()
        self.stage("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.stage("index.md", f"## Server\n{second}")
        self.write("index.md", f"## Server\n{first}")
        result = self.cli("--staged", "--explain")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.run_git("add", "index.md")
        warnings = review_commits(self.root, "HEAD", staged=True)["possible_retargets"]
        self.assertEqual(sorted(w["link_position"] for w in warnings), [1, 2])

    def test_staged_repair_and_unstaged_regression(self):
        self.stage("lost.md", "Found")
        (self.root / "lost.md").unlink()
        self.write("index.md", "[missing](miss.md)")
        result = self.cli("--staged", "--format", "markdown")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("to staged changes", result.stdout)
        self.assertIn("No longer reported: 1", result.stdout)

    def test_staged_quoted_list_example_does_not_hide_broken_link(self):
        doc = "- > ~~~md\n  > [Example](demo.md)\n  > ~~~\n  > [Read](guide.md#gone)"
        self.stage("notes.md", doc)
        self.write("notes.md", doc.replace("#gone", "#setup"))
        finding, = review_commits(self.root, "HEAD", staged=True)["introduced"]
        self.assertEqual((finding["line"], finding["reason"], finding["target"]),
                         (4, "missing anchor", "guide.md#gone"))
        self.run_git("add", "notes.md")
        self.assertEqual(review_commits(self.root, "HEAD", staged=True)["introduced"], [])

    def test_staged_delete_with_untracked_replacement(self):
        self.run_git("rm", "--cached", "guide.md")
        result = self.cli("--staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("..index", result.stdout)
        self.assertIn("missing guide.md#setup", result.stdout)

    def test_real_empty_files_and_intent_to_add(self):
        self.stage("empty.md", "")
        self.write("future.md", "Future docs")
        self.run_git("add", "-N", "future.md")
        self.stage("index.md", "[ok](empty.md) [future](future.md)")
        report = review_commits(self.root, "HEAD", staged=True)
        self.assertEqual(report["after_files"], 3)
        self.assertEqual([f["target"] for f in report["introduced"]], ["future.md"])

    def test_symlink_replaces_regular_file(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").decode().strip()
        self.run_git("update-index", "--add", "--cacheinfo", f"120000,{oid},guide.md")
        report = review_commits(self.root, "HEAD", staged=True)
        self.assertEqual(report["after_files"], 1)
        self.assertEqual(report["introduced"][0]["reason"], "missing")

    def test_unmerged_entry_rejected(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").decode().strip()
        unmerged = f"0 {'0' * len(oid)}\tguide.md\n100644 {oid} 2\tguide.md\n"
        subprocess.run(["git", "-C", self.root, "update-index", "--index-info"],
                       input=unmerged, text=True, check=True)
        result = self.cli("--staged", "--format", "json")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unmerged", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_missing_diff_order_file_does_not_block_staged_review(self):
        self.stage("index.md", "[Start](missing.md)")
        self.write("index.md", "[Start](guide.md#setup)")
        self.run_git("config", "diff.orderFile", "old display order.txt")
        index = self.root / ".git" / "index"
        before = index.read_bytes()
        result = self.cli("--staged", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        finding, = json.loads(result.stdout)["introduced"]
        self.assertEqual((finding["source"], finding["target"]), ("index.md", "missing.md"))
        self.assertEqual(index.read_bytes(), before)
        self.assertEqual(self.run_git("config", "--get", "diff.orderFile").strip(),
                         b"old display order.txt")
        self.run_git("add", "index.md")
        self.assertEqual(self.cli("--staged").returncode, 0)

    def test_unreadable_index_has_a_staged_review_diagnostic(self):
        # Only damage the disposable repository created for this test.
        (self.root / ".git" / "index").write_bytes(b"invalid index")
        result = self.cli("--staged", "--format", "json", "--fail-on", "never")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("git diff --cached", result.stderr)
        self.assertNotIn("Git -c failed", result.stderr)

    def test_nested_directory_and_configured_relative_diff(self):
        folder = self.root / "sub"
        folder.mkdir()
        self.run_git("config", "diff.relative", "true")
        self.stage("outside.md", "[Broken](absent.md)")
        report = review_commits(folder, "HEAD", staged=True)
        self.assertEqual(report["introduced"][0]["source"], "outside.md")

    def test_linked_worktree_uses_its_own_index(self):
        primary = self.root
        linked = primary.parent / "linked worktree"
        self.run_git("worktree", "add", "-q", "--detach", str(linked), "HEAD")
        self.stage("index.md", "[Main](primary-only.md)")
        primary_index = primary / ".git" / "index"
        self.root = linked
        self.stage("index.md", "[Linked](linked-only.md)")
        self.write("index.md", "Fixed in the editor")
        linked_index = Path(self.run_git("rev-parse", "--absolute-git-dir").decode().strip()) / "index"
        originals = [path.read_bytes() for path in (primary_index, linked_index)]
        for checkout, target in ((primary, "primary-only.md"), (linked, "linked-only.md")):
            report = review_commits(checkout, "HEAD", staged=True)
            self.assertEqual([item["target"] for item in report["introduced"]], [target])
        self.assertEqual(originals, [path.read_bytes() for path in (primary_index, linked_index)])

    def test_sparse_index_can_check_a_page_outside_the_checkout(self):
        (self.root / "manual").mkdir()
        (self.root / "docs").mkdir()
        self.write("manual/ref.md", "# Options\nChoose a mode.")
        self.write("docs/start.md", "[More](../manual/ref.md#options)")
        self.write("index.md", "# Home")
        self.save()
        help_text = subprocess.run(["git", "-C", self.root, "sparse-checkout", "set", "-h"],
                                   capture_output=True)
        if b"sparse-index" not in help_text.stdout + help_text.stderr:
            self.skipTest("Git without sparse-index support")
        self.run_git("sparse-checkout", "set", "--cone", "--sparse-index", "docs")
        missing = self.root / "manual" / "ref.md"
        self.assertFalse(missing.exists())
        self.stage("docs/start.md", "[Good](../manual/ref.md#options) [Bad](../manual/ref.md#removed)")
        index = self.root / ".git" / "index"
        original = index.read_bytes()
        for base in ("HEAD", None):
            report = review_commits(self.root / "docs", base, staged=True)
            self.assertEqual([(f["reason"], f["target"]) for f in report["introduced"]],
                             [("missing anchor", "../manual/ref.md#removed")])
            self.assertEqual(index.read_bytes(), original)
            self.assertFalse(missing.exists())

    def test_other_base(self):
        self.write("lost.md", "Fix")
        self.save()
        report = review_commits(self.root, self.first, staged=True)
        self.assertEqual(report["no_longer_reported"], 1)
        self.assertEqual(review_commits(self.root, "HEAD", staged=True)["no_longer_reported"], 0)

    def test_spaces_assets_and_rename(self):
        self.run_git("mv", "guide.md", "renamed file.md")
        self.stage("café.png", "Example")
        self.stage("index.md", "[server](renamed%20file.md#setup) ![icon](caf%C3%A9.png)")
        (self.root / "café.png").unlink()
        data = review_commits(self.root, "HEAD", staged=True)
        self.assertEqual(data["current_problems"], 0)
        self.assertEqual(data["after_files"], 2)

    def test_invalid_combinations(self):
        for args in ((), ("--staged", "--merge-base"), ("--staged", "HEAD", "HEAD")):
            self.assertEqual(self.cli(*args).returncode, 2)

    def test_advisory_policy(self):
        self.stage("index.md", "[Bad](missing.md)")
        result = self.cli("--staged", "--fail-on", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("missing.md", result.stdout)

    def test_bare_repository_rejected(self):
        bare = self.root.parent / "bare.git"
        self.run_git("clone", "--bare", "-q", str(self.root), str(bare))
        with self.assertRaisesRegex(ValueError, "non-bare"):
            review_commits(bare, "HEAD", staged=True)


if __name__ == "__main__":
    unittest.main()
