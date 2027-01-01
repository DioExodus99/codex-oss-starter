import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from review_git import relative_path, review_commits


@unittest.skipUnless(shutil.which("git"), "Git required")
class GitReviewTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "with spaces"
        self.root.mkdir()
        self.run_git("init", "-q")
        self.write("index.md", "[Server](guide.md#setup)\n[Old](lost.md)")
        self.write("guide.md", "# Setup\nServer\n# Setup\nClient")
        self.first = self.save()

    def run_git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), "-c", "user.name=Example",
                                        "-c", "user.email=test@example.invalid",
                                        "-c", "commit.gpgsign=false", *args])

    def write(self, path, content):
        (self.root / path).write_text(content, encoding="utf-8")

    def save(self):
        self.run_git("add", "-A")
        self.run_git("commit", "-qm", "Test snapshot")
        return self.run_git("rev-parse", "HEAD").decode().strip()

    def cli(self, *args):
        return subprocess.run([sys.executable, str(Path(__file__).with_name("review_git.py")),
                               "--repo", str(self.root), *args], text=True, capture_output=True)

    def test_follow_edits_in_git(self):
        block = "# Setup\nStart the server.\nCheck the local logs."
        self.write("guide.md", block + "\n# Setup\nClient")
        previous = self.save()
        self.write("guide.md", "# Setup\nClient\n" + block + "\nMore information.")
        head = self.save()
        self.assertEqual(self.cli(previous, head).returncode, 0)
        result = self.cli(previous, head, "--follow-edits", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        warning, = json.loads(result.stdout)["possible_retargets"]
        self.assertEqual(warning["evidence"]["matched_lines"], 2)
        self.assertEqual(warning["suggested_anchor"], "setup-1")

    def test_explain_git_json_and_summary(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        head = self.save()
        args = (self.first, head, "--fail-on", "new", "--explain", "--format")
        result = self.cli(*args, "json")
        self.assertEqual(result.returncode, 0, result.stderr)
        warning, = json.loads(result.stdout)["possible_retargets"]
        self.assertEqual(warning["evidence"], dict(match="exact_body", before_line=1,
                                                   landing_line=1, matched_line=3))
        self.assertIn("same section body on line 3", self.cli(*args, "markdown").stdout)

    def test_summary_keeps_moves_advisory(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        head = self.save()
        args = (self.first, head, "--format", "markdown")
        strict = self.cli(*args)
        advisory = self.cli(*args, "--fail-on", "new")
        self.assertEqual(strict.returncode, 1)
        self.assertEqual(advisory.returncode, 0, advisory.stderr)
        self.assertEqual(strict.stdout, advisory.stdout)
        self.assertIn(f"{self.first[:12]} to {head[:12]}", advisory.stdout)
        self.assertIn("Possible section moves (1)", advisory.stdout)
        self.assertIn("index.md:1: check guide.md#setup (review #setup-1)", advisory.stdout)

    def test_move_and_uncommitted_edits(self):
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        second = self.save()
        self.write("index.md", "staged")
        self.run_git("add", "index.md")
        self.write("index.md", "unstaged")
        self.write("untracked.md", "[ignored](missing.md)")
        state = self.run_git("status", "--porcelain")
        result = self.cli("HEAD~1", "--format", "json")
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual((data["base_commit"], data["head_commit"]), (self.first, second))
        self.assertEqual(data["introduced"], [])
        self.assertEqual(data["possible_retargets"][0]["suggested_anchor"], "setup-1")
        self.assertEqual(state, self.run_git("status", "--porcelain"))
        self.assertEqual(self.run_git("show", ":index.md"), b"staged")
        self.assertEqual((self.root / "index.md").read_text(), "unstaged")

    def test_batch_reader_requires_complete_matching_objects(self):
        from unittest.mock import patch
        from review_git import read_blobs
        oid = b"a" * 40
        valid = oid + b" blob 3\na\nb\n"
        for reply in (b"", oid + b" missing\n", valid[:-1], valid + b"unexpected",
                      valid.replace(b"blob", b"tree"), valid.replace(b"3", b"-1"),
                      valid.replace(oid, b"b"*40)):
            with self.subTest(reply=reply), patch("review_git.git", return_value=reply):
                with self.assertRaises(ValueError):
                    list(read_blobs(self.root, [oid]))
        with patch("review_git.git", return_value=valid):
            self.assertEqual(list(read_blobs(self.root, [oid])), [b"a\nb"])

    def test_assets_and_directories_without_placeholders(self):
        from review_git import inventory, snapshot, tree_entries
        (self.root / "a b/sub").mkdir(parents=True)
        self.write("a b/sub/Café.png", "image")
        self.write("index.md", "[dir](a%20b/) [pic](a%20b/sub/Caf%C3%A9.png) [partial](a)")
        head = self.save()
        entries = tree_entries(self.root, head)
        lookup = inventory(entries)
        for path in ("a b", "a b/sub", "a b/sub/Café.png"):
            self.assertTrue(lookup(path))
        for path in ("a", "a b/s", "a b/sub/café.png", "a b/sub/Café.png/x", "unknown"):
            self.assertFalse(lookup(path))
        dest = self.root.parent / "temporary"
        snapshot(self.root, entries, {}, dest)
        self.assertFalse((dest / "a b").exists())
        self.assertTrue((dest / "guide.md").is_file())
        report = review_commits(self.root, self.first, head)
        self.assertEqual([f["target"] for f in report["introduced"]], ["a"])
        self.run_git("rm", "-qr", "a b")
        staged = review_commits(self.root, head, staged=True)
        self.assertCountEqual([f["target"] for f in staged["introduced"]],
                              ["a%20b/", "a%20b/sub/Caf%C3%A9.png"])

    def test_ignored_markdown_is_present_but_not_parsed(self):
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules/lib.md").write_bytes(b"\xff")
        self.write("index.md", "[manual](node_modules/lib.md#setup) [dir](node_modules)")
        self.run_git("add", "-f", "node_modules/lib.md")
        head = self.save()
        report = review_commits(self.root, self.first, head)
        self.assertEqual(report["after_files"], 2)
        self.assertEqual(report["introduced"], [])

    @unittest.skipIf(sys.platform == "win32", "POSIX byte filenames")
    def test_ignored_names_do_not_hide_staged_or_committed_findings(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").strip()
        names = [b"node_modules/vendor/raw-\xff.MD", b"tools/.venv/C:guide.md",
                 b"build/__pycache__/part\\notes.md"]
        self.write("index.md", "[ignored folder](node_modules/) [bad](missing.md)")
        self.run_git("add", "index.md")
        subprocess.run(["git", "-C", self.root, "update-index", "-z", "--index-info"],
                       input=b"".join(b"100644 " + oid + b"\t" + name + b"\0" for name in names),
                       check=True)
        staged = review_commits(self.root, self.first, staged=True, find_renames=True)
        self.run_git("commit", "-qm", "Tracked dependencies")
        committed = review_commits(self.root, self.first, find_renames=True)
        for report in (staged, committed):
            self.assertEqual(report["after_files"], 2)
            self.assertEqual([f["target"] for f in report["introduced"]], ["missing.md"])

    @unittest.skipIf(sys.platform == "win32", "POSIX byte filenames")
    def test_similar_folder_name_does_not_skip_invalid_markdown_path(self):
        oid = self.run_git("rev-parse", "HEAD:guide.md").strip()
        subprocess.run(["git", "-C", self.root, "update-index", "-z", "--index-info"],
                       input=b"100644 " + oid + b"\tnode_modules-extra/private-\xff.md\0", check=True)
        result = self.cli("--staged", "--fail-on", "never")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Markdown path", result.stderr)
        self.assertIn("UTF-8", result.stderr)
        self.assertNotIn("private-", result.stderr)

    @unittest.skipIf(sys.platform == "win32", "POSIX byte filenames")
    def test_unrelated_non_utf8_asset_name_does_not_block_review(self):
        content = self.run_git("rev-parse", "HEAD:guide.md").strip()
        subprocess.run(["git", "-C", self.root, "update-index", "-z", "--index-info"],
                       input=b"100644 " + content + b"\tassets/other-\xff.png\x00", check=True)
        self.run_git("commit", "-qm", "Fixture with raw asset filename")
        self.assertEqual(review_commits(self.root, self.first)["introduced"], [])

    def test_literal_status_of_directory_named_like_markdown(self):
        (self.root / "folder.md").mkdir()
        self.write("folder.md/data.txt", "hello")
        self.write("index.md", "[folder](folder.md#chapter)")
        self.save()
        self.assertFalse(review_commits(self.root, self.first)["introduced"])
        saved = self.root.parent / "bookmarks.txt"
        saved.write_text("folder.md#chapter")
        with self.assertRaisesRegex(ValueError, "expected Markdown file"):
            review_commits(self.root, "HEAD", bookmarks=saved)

    def test_directory_syntax_for_staged_and_committed_assets(self):
        (self.root / "images").mkdir()
        self.write("images/icon.svg", "icon")
        self.write("image", "regular file")
        self.write("index.md", "[ok](images/) [ok](images%2F) [ok](images/icon.svg)\n"
                   "[file](image/) [icon](images/icon.svg%2F) [page](guide.md/#setup)\n"
                   "[missing](other/) [root](/)")
        self.run_git("add", "-A")
        staged = review_commits(self.root, self.first, staged=True)
        head = self.save()
        for report in (staged, review_commits(self.root, self.first, head)):
            self.assertEqual([(f["target"], f["reason"]) for f in report["introduced"]], [
                ("image/", "not a directory"), ("images/icon.svg%2F", "not a directory"),
                ("guide.md/#setup", "not a directory"), ("other/", "missing")])

    def test_assets_and_multiple_batches(self):
        (self.root / "my asset.png").write_bytes(b"\xff\0")
        for i in range(35):
            self.write(f"café {i}.md", f"# Page {i}\n[asset](my%20asset.png)")
        second = self.save()
        self.assertEqual(self.cli(self.first).returncode, 0)
        (self.root / "my asset.png").unlink()
        self.save()
        report = review_commits(self.root, second)
        self.assertEqual(len(report["introduced"]), 35)
        self.assertEqual(report["previous_problems"], 1)

    def test_read_each_markdown_object_once_but_check_each_path(self):
        from unittest.mock import patch
        import review_git

        for folder in ("left", "right"):
            (self.root / folder).mkdir()
            self.write(folder + "/copy.md", "[icon](icon.png)")
            self.write(folder + "/icon.png", "asset")
        base = self.save()
        self.run_git("rm", "-q", "right/icon.png")
        self.run_git("mv", "left/copy.md", "left/moved.md")
        self.write("right/new.MD", "[icon](icon.png)")
        self.write("guide.md", "# Setup\nClient\n# Setup\nServer")
        self.run_git("add", "-A")
        self.write("right/new.MD", "[dirty](unstaged.md)")

        expected = [self.run_git("rev-parse", spec).strip() for spec in
                    ("HEAD:index.md", "HEAD:guide.md", "HEAD:left/copy.md", ":guide.md")]
        for staged in (True, False):
            if not staged:
                self.run_git("commit", "-qm", "Review the index")
            with patch("review_git.git", wraps=review_git.git) as calls:
                report = review_commits(self.root, base, staged=staged, find_renames=True)
            requested = [oid for call in calls.call_args_list if call.args[1] == "cat-file"
                         for oid in call.kwargs["data"].splitlines()]
            self.assertCountEqual(requested, expected)
            self.assertEqual(report["after_files"], 5)
            self.assertEqual([(f["source"], f["target"]) for f in report["introduced"]],
                             [("right/copy.md", "icon.png"), ("right/new.MD", "icon.png")])
            self.assertEqual(report["possible_retargets"][0]["suggested_anchor"], "setup-1")

    def test_repeated_paths_keep_per_link_checks_in_each_snapshot(self):
        from unittest.mock import patch
        import review_git

        for folder in ("left", "right"):
            (self.root / folder).mkdir()
            self.write(folder + "/ref.md", "# Run\n# Stop")
            self.write(folder + "/list.md", "[first](ref.md#run)\n[second](ref.md?view=1#stop)\n"
                       "[again](ref%2Emd#stop)\n[folder](ref.md/)\n")
        base = self.save()
        self.write("right/ref.md", "# Run")
        self.run_git("add", "right/ref.md")
        self.write("right/ref.md", "# Run\n# Stop")
        with patch("review_git.local_path", wraps=review_git.local_path) as resolve:
            report = review_commits(self.root, base, staged=True)
        # One component walk for the decoded filename per directory per snapshot.
        paths = [args for args, _ in resolve.call_args_list if args[2] == "ref.md"]
        self.assertEqual(len(paths), 4)
        self.assertEqual(len(set(paths)), 4)
        self.assertEqual([(i["source"], i["line"], i["target"]) for i in report["introduced"]], [
            ("right/list.md", 2, "ref.md?view=1#stop"), ("right/list.md", 3, "ref%2Emd#stop")])
        self.assertEqual(report["current_problems"], 5)  # Two bad slashes and lost.md also remain.
        self.run_git("add", "right/ref.md")
        self.assertEqual(review_commits(self.root, base, staged=True)["introduced"], [])

    def test_snapshot_copy_fallback_preserves_raw_bytes_and_rejects_collisions(self):
        from unittest.mock import patch
        from review_git import snapshot

        oid = self.run_git("rev-parse", "HEAD:guide.md").strip()
        sources = {}
        folder = self.root.parent / "snapshots"
        folder.mkdir()
        before, after = folder / "old", folder / "new"
        snapshot(self.root, {b"guide.md": oid}, sources, before)
        with (patch.object(Path, "hardlink_to", side_effect=[OSError(), NotImplementedError()]),
              patch("review_git.git", side_effect=AssertionError("unexpected second read"))):
            snapshot(self.root, {b"moved.md": oid, b"other.MD": oid}, sources, after)
            for name in ("moved.md", "other.MD"):
                self.assertEqual((after / name).read_bytes(), (before / "guide.md").read_bytes())
        with patch("review_git.markdown_path", return_value=Path("same.md")):
            with self.assertRaises(FileExistsError):
                snapshot(self.root, {b"A.md": oid, b"a.md": oid}, sources, folder / "collision")
        self.assertEqual((folder / "collision/same.md").read_bytes(), (before / "guide.md").read_bytes())

    def test_diverged_branches(self):
        self.write("lost.md", "fixed on base only")
        base = self.save()
        self.run_git("checkout", "-q", "--detach", self.first)
        self.write("note.md", "new on topic")
        head = self.save()
        self.assertEqual(self.cli(base, head).returncode, 1)
        report = review_commits(self.root, base, head, merge_base=True)
        self.assertEqual(report["base_commit"], self.first)
        self.assertEqual(report["introduced"], [])

    def test_multiple_merge_bases_require_an_explicit_comparison(self):
        self.write("index.md", "[Read](removed.md)")
        broken = self.save()
        self.run_git("checkout", "-q", "--detach", self.first)
        self.write("index.md", "[Read](guide.md)")
        fixed = self.save()

        # The two branches independently merge the same tips, resolving the
        # link differently. Neither common ancestor is better than the other.
        def merge(left, right):
            return self.run_git("commit-tree", left + "^{tree}", "-p", left, "-p", right,
                                "-m", "Crossed merge").decode().strip()

        base, head = merge(fixed, broken), merge(broken, fixed)
        self.run_git("branch", "review-base", base)
        self.run_git("branch", "review-head", head)
        self.assertEqual(self.cli(broken, head).returncode, 0)
        self.assertEqual(self.cli(fixed, head).returncode, 1)
        result = self.cli("--merge-base", "review-base", "review-head",
                          "--fail-on", "never", "--format", "json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("Multiple merge bases", result.stderr)
        self.assertIn("git merge-base --all <base> <head>", result.stderr)
        self.assertIn("without --merge-base", result.stderr)
        for value in (base, head, "review-base", "review-head"):
            self.assertNotIn(value, result.stderr)

    def test_bad_revision(self):
        self.assertEqual(self.cli("no-such-ref").returncode, 2)
        with self.assertRaises(ValueError):
            review_commits(self.root, "--help")

    def test_foreign_hook_stores_cannot_redirect_a_staged_review(self):
        from unittest.mock import patch
        other = self.root.parent / "other project"
        self.run_git("init", "-q", str(other))
        (other / "secret.md").write_text("Unrelated", encoding="utf-8")
        self.run_git("-C", str(other), "add", "secret.md")
        self.run_git("-C", str(other), "commit", "-qm", "Unrelated")
        foreign = self.run_git("-C", str(other), "rev-parse", "HEAD").decode().strip()
        self.write("index.md", "[Broken](gone.md)")
        self.run_git("add", "index.md")
        store = other / ".git" / "objects"
        incoming = store / "incoming"
        incoming.mkdir()
        hook = dict(GIT_DIR=str(other / ".git"), GIT_OBJECT_DIRECTORY=str(incoming),
                    GIT_QUARANTINE_PATH=str(incoming), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(store))
        with patch.dict(os.environ, hook):
            result = self.cli("--staged")
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("gone.md", result.stdout)
            self.assertEqual(self.cli(foreign, foreign).returncode, 2)
            self.assertEqual(os.environ["GIT_OBJECT_DIRECTORY"], str(incoming))

    def test_foreign_hook_history_does_not_hide_a_parent(self):
        from unittest.mock import patch
        from trace_section import trace

        self.write("index.md", "[Broken](gone.md)")
        head = self.save()
        other = self.root.parent / "other.git"
        self.run_git("init", "-q", "--bare", str(other))
        # Both a shallow boundary and a parentless graft can hide HEAD's parent.
        boundary = other / "incoming history"
        boundary.write_text(head + "\n", encoding="ascii")
        for key in ("GIT_SHALLOW_FILE", "GIT_GRAFT_FILE"):
            hook = {"GIT_DIR": str(other), key: str(boundary)}
            with self.subTest(key=key), patch.dict(os.environ, hook):
                report = review_commits(self.root, self.first, merge_base=True)
                self.assertEqual(report["base_commit"], self.first)
                self.assertEqual(report["introduced"][0]["target"], "gone.md")
                staged = review_commits(self.root, "HEAD~1", staged=True)
                self.assertEqual(staged["introduced"], report["introduced"])
                history = trace(self.root, "guide.md", "setup", "HEAD~1")
                self.assertEqual(history["commits_checked"], 2)
                self.assertEqual(os.environ[key], str(boundary))

    def test_receiving_repository_keeps_its_shallow_boundary(self):
        from unittest.mock import patch
        self.write("index.md", "Updated")
        head = self.save()
        linked = self.root.parent / "linked worktree"
        self.run_git("worktree", "add", "-q", "--detach", str(linked), "HEAD")
        private = self.run_git("-C", str(linked), "rev-parse", "--absolute-git-dir")
        boundary = self.root / ".git" / "incoming shallow"
        boundary.write_text(head + "\n", encoding="ascii")
        for caller in (self.root / ".git", os.fsdecode(private.removesuffix(b"\n")), linked / ".git"):
            with patch.dict(os.environ, GIT_DIR=str(caller), GIT_SHALLOW_FILE=str(boundary)):
                for checkout in (self.root, linked):
                    with self.subTest(caller=caller, checkout=checkout):
                        with self.assertRaisesRegex(ValueError, "Cannot resolve the base"):
                            review_commits(checkout, "HEAD~1")
                        self.assertEqual(review_commits(checkout, "HEAD")["head_commit"], head)
        self.assertEqual(self.cli("HEAD~1", "HEAD").returncode, 0)

    def test_relative_hook_history_follows_the_caller_across_worktrees(self):
        self.write("index.md", "Updated")
        head = self.save()
        linked = self.root.parent / "linked worktree"
        self.run_git("worktree", "add", "-q", "--detach", str(linked), "HEAD")
        boundary = self.root / ".git" / "incoming history"
        boundary.write_text(head + "\n", encoding="ascii")
        for key in ("GIT_SHALLOW_FILE", "GIT_GRAFT_FILE"):
            env = dict(os.environ, GIT_DIR=".")
            env[key] = boundary.name
            for script, checkout, args in (
                    ("review_git.py", self.root, ["--staged", "HEAD~1", "--fail-on", "never"]),
                    ("trace_section.py", linked, ["guide.md", "setup", "HEAD~1"])):
                with self.subTest(key=key, script=script):
                    command = [sys.executable, str(Path(__file__).resolve().with_name(script)),
                               "--repo", str(checkout), *args]
                    result = subprocess.run(command, cwd=boundary.parent, env=env,
                                            text=True, capture_output=True)
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("local history", result.stderr)
                    self.assertNotIn(str(boundary), result.stderr)
        self.assertEqual(boundary.read_text(encoding="ascii"), head + "\n")

    def test_same_repository_can_use_incoming_objects_and_alternates(self):
        from unittest.mock import patch
        linked = self.root.parent / "linked worktree"
        self.run_git("worktree", "add", "-q", "--detach", str(linked), "HEAD")
        store = self.root / ".git" / "objects"
        incoming = store / "incoming"
        incoming.mkdir()
        hook = dict(GIT_DIR=str(self.root / ".git"), GIT_OBJECT_DIRECTORY=str(incoming),
                    GIT_QUARANTINE_PATH=str(incoming), GIT_ALTERNATE_OBJECT_DIRECTORIES=str(store))
        with patch.dict(os.environ, hook):
            tree = self.run_git("rev-parse", "HEAD^{tree}").decode().strip()
            proposed = self.run_git("commit-tree", tree, "-p", "HEAD", "-m", "Incoming").decode().strip()
            self.assertEqual(self.cli("HEAD", proposed).returncode, 0)
            result = review_commits(linked, "HEAD", proposed)
            self.assertEqual(result["head_commit"], proposed)
        self.assertEqual(self.cli("HEAD", proposed).returncode, 2)
        with patch.dict(os.environ, {"GIT_ALTERNATE_OBJECT_DIRECTORIES": str(incoming)}):
            self.assertEqual(self.cli("HEAD", proposed).returncode, 0)

    def test_hook_relative_objects_follow_the_caller_only_in_the_receiving_repo(self):
        linked = self.root.parent / "linked"
        self.run_git("worktree", "add", "-q", "--detach", str(linked), "HEAD")
        other = self.root.parent / "other"
        self.run_git("clone", "--quiet", "--local", str(self.root), str(other))
        (linked / "index.md").write_text("[Broken](gone.md)", encoding="utf-8")
        self.run_git("-C", str(linked), "add", "index.md")
        git_dir = self.root / ".git"
        incoming = "objects/incoming" + os.pathsep + "objects"
        (git_dir / incoming).mkdir()
        hook = dict(os.environ, GIT_DIR=".", GIT_OBJECT_DIRECTORY=incoming,
                    GIT_ALTERNATE_OBJECT_DIRECTORIES="objects")
        proposed = subprocess.check_output(
            ["git", "-c", "user.name=Example", "-c", "user.email=test@example.invalid",
             "commit-tree", "HEAD^{tree}", "-p", "HEAD", "-m", "Incoming"],
            cwd=git_dir, env=hook, text=True).strip()
        quoted = r'"objects/\151ncoming' + os.pathsep + 'objects"'
        alternates = dict(os.environ, GIT_DIR=".",
                          GIT_ALTERNATE_OBJECT_DIRECTORIES=os.pathsep.join(["objects", quoted]))
        for env in (hook, alternates):
            subprocess.run(["git", "cat-file", "-e", proposed], cwd=git_dir, env=env, check=True)
            for checkout, args, expected in (
                    (self.root, ["HEAD", proposed], 0),
                    (linked, ["--staged", proposed], 1),
                    (other, ["HEAD", proposed], 2)):
                with self.subTest(checkout=checkout, incoming="GIT_OBJECT_DIRECTORY" in env):
                    command = [sys.executable, str(Path(__file__).resolve().with_name("review_git.py")),
                               "--repo", str(checkout), *args]
                    result = subprocess.run(command, cwd=git_dir, env=env, text=True, capture_output=True)
                    self.assertEqual(result.returncode, expected, result.stderr)
                    if checkout == linked:
                        self.assertIn("gone.md", result.stdout)

    def test_hook_alternates_preserve_git_quoting_and_empty_entries(self):
        from review_git import hook_alternates

        quoted = r'"keep\"this\\path"'
        absolute = os.path.join(os.getcwd(), 'keep"this\\path')
        expected = '"' + absolute.replace("\\", "\\\\").replace('"', '\\"') + '"'
        value = os.pathsep.join(["", "#ignored", quoted, ""])
        self.assertEqual(hook_alternates(value), os.pathsep.join(["", "#ignored", expected, ""]))
        for invalid in (r'"truncated', r'"bad\q"', r'"nul\000byte"', r'"bad"suffix'):
            self.assertEqual(hook_alternates(invalid), invalid)

    def test_branch_tag_collision_requires_a_qualified_revision(self):
        name = "private-release"
        self.run_git("branch", name, self.first)
        self.write("index.md", "[New](gone.md)")
        head = self.save()
        self.run_git("tag", name, head)
        self.run_git("config", "core.warnAmbiguousRefs", "false")
        for args in (("--staged", name), ("--merge-base", name, "HEAD"),
                     (self.first, name), (name + "~0", head)):
            with self.subTest(args=args):
                result = self.cli(*args, "--format", "json", "--fail-on", "never")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertIn("Ambiguous revision", result.stderr)
                self.assertIn("refs/heads/", result.stderr)
                self.assertIn("refs/tags/", result.stderr)
                self.assertNotIn(name, result.stderr)
        branch = self.cli("--staged", "refs/heads/" + name)
        self.assertEqual(branch.returncode, 1, branch.stderr)
        self.assertIn("gone.md", branch.stdout)
        self.assertEqual(self.cli("--staged", "refs/tags/" + name).returncode, 0)
        self.assertEqual(self.run_git("config", "--get", "core.warnAmbiguousRefs").strip(), b"false")

    def test_short_object_name_can_collide_but_full_id_still_works(self):
        self.write("index.md", "[New](gone.md)")
        self.save()
        self.run_git("tag", self.first[:12], "HEAD")
        self.run_git("tag", self.first, "HEAD")
        short = self.cli(self.first[:12], "HEAD")
        self.assertEqual(short.returncode, 2, short.stderr)
        self.assertIn("Ambiguous revision", short.stderr)
        full = self.cli(self.first, "HEAD")
        self.assertEqual(full.returncode, 1, full.stderr)
        self.assertIn("gone.md", full.stdout)

    def test_unrelated_git_diagnostics_do_not_reject_a_revision(self):
        from unittest.mock import patch
        from review_git import commit
        warnings = (b"warning: message mentions warning: refname 'release' is ambiguous.\n"
                    b"warning: refname 'release' is ambiguous. More details\n")
        result = subprocess.CompletedProcess([], 0, self.first.encode() + b"\n", warnings)
        with patch("subprocess.run", return_value=result):
            self.assertEqual(commit(self.root, "release"), self.first)

    def test_git_symlink_is_not_followed(self):
        oid = subprocess.check_output(["git", "-C", str(self.root), "hash-object", "-w", "--stdin"],
                                      input=b"guide.md").decode().strip()
        self.run_git("update-index", "--add", "--cacheinfo", f"120000,{oid},alias.md")
        self.run_git("commit", "-qm", "symlink")
        self.assertEqual(review_commits(self.root, self.first)["after_files"], 2)

    def test_unsafe_names(self):
        for name in ("../guide", "/outside", "a/./b", "C:/escape", "a\\b"):
            with self.assertRaises(ValueError):
                relative_path(name)
