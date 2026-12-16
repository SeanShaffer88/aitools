"""Prove local branch setup and review notes without a remote repository."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-git-task.py"


@unittest.skipUnless(shutil.which("git"), "Git is required")
class TaskTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="toolbox git tests ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / "project"
        self.tasks = self.root / "tasks"
        self.repo.mkdir()
        self.tasks.mkdir()
        self.run_git(self.repo, "init", "-q", "--initial-branch=main")
        self.run_git(self.repo, "config", "user.name", "Toolbox Fixture")
        self.run_git(self.repo, "config", "user.email", "fixture@example.invalid")
        self.run_git(self.repo, "config", "core.autocrlf", "false")
        self.source = self.repo / "example.txt"
        self.source.write_text("committed text\n", encoding="utf-8")
        self.run_git(self.repo, "add", "example.txt")
        self.run_git(self.repo, "commit", "-qm", "fixture base")

    def run_git(self, root, *args, data=None):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = os.devnull
        return subprocess.run(["git", "-C", str(root), *map(str, args)], input=data,
                              capture_output=True, check=True, env=env, text=True, timeout=12)

    def run_tool(self, *flags, wanted=0):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, flags)],
                                capture_output=True, text=True, timeout=18)
        self.assertEqual(result.returncode, wanted, (result.stdout, result.stderr))
        return json.loads(result.stdout)

    def prepare(self, *options, task="update-docs", wanted=0):
        return self.run_tool("prepare", "--repo", self.repo, "--work-root", self.tasks,
                             "--task", task, *options, wanted=wanted)

    def approved(self):
        receipt = self.prepare()
        return self.prepare("--create", "--approve-sha256", receipt["plan_sha256"])

    def test_preview_no_creation_and_no_overwrite(self):
        original = self.source.read_bytes()
        response = self.prepare()
        self.assertEqual(response["status"], "planned")
        self.assertEqual(list(self.tasks.iterdir()), [])
        self.assertEqual(self.source.read_bytes(), original)
        self.assertNotIn("toolbox/update-docs", self.run_git(self.repo, "branch", "--list").stdout)
        self.assertFalse(response["pushed"])

    def test_create_preserves_dirty_checkout_and_skips_hook(self):
        hook = self.repo / ".git" / "hooks" / "post-checkout"
        hook.write_text("#!/bin/sh\nprintf marked > TOOLBOX_HOOK_WAS_RUN\n", encoding="utf-8", newline="\n")
        hook.chmod(0o755)
        self.source.write_bytes(b"dirty text\n")
        private = self.repo / "untracked.txt"
        private.write_bytes(b"leave it alone")
        opened = self.approved()
        task = Path(opened["work_area"])
        self.assertEqual(opened["status"], "created")
        self.assertEqual(self.run_git(task, "branch", "--show-current").stdout.strip(), "toolbox/update-docs")
        self.assertEqual((task / "example.txt").read_text(), "committed text\n")
        self.assertFalse((task / "untracked.txt").exists())
        self.assertFalse((task / "TOOLBOX_HOOK_WAS_RUN").exists())
        self.assertEqual(self.source.read_bytes(), b"dirty text\n")
        self.assertEqual(private.read_bytes(), b"leave it alone")
        self.assertEqual(self.run_git(self.repo, "branch", "--show-current").stdout.strip(), "main")
        self.assertEqual(self.prepare(wanted=2)["status"], "refused")

    def test_stale_plan_and_bad_name_refuse(self):
        p = self.prepare()
        self.run_git(self.repo, "commit", "--allow-empty", "-qm", "new base")
        got = self.prepare("--create", "--approve-sha256", p["plan_sha256"], wanted=2)
        self.assertIn("does not match", got["reason"])
        self.assertFalse((self.tasks / "update-docs").exists())
        self.prepare(task="con", wanted=2)
        self.prepare(task="nested/branch", wanted=2)

    def test_collision_on_case_alias_and_filter_configuration(self):
        self.run_git(self.repo, "branch", "Toolbox/UPDATE-DOCS")
        self.assertIn("branch", self.prepare(wanted=2)["reason"])
        self.run_git(self.repo, "config", "filter.fixture.smudge", "unused-fixture-command")
        self.assertIn("filters", self.prepare(task="safe-task", wanted=2)["reason"])

    def test_declared_link_refused_without_checkout(self):
        h = self.run_git(self.repo, "hash-object", "-w", "--stdin", data="example.txt").stdout.strip()
        self.run_git(self.repo, "update-index", "--add", "--cacheinfo", f"120000,{h},link")
        self.run_git(self.repo, "commit", "-qm", "synthetic link object")
        self.assertIn("link", self.prepare(wanted=2)["reason"])
        self.assertEqual(list(self.tasks.iterdir()), [])

    def test_draft_lists_only_committed_changes(self):
        task = self.approved()
        root = Path(task["work_area"])
        (root / "example.txt").write_text("edited text\n", encoding="utf-8")
        self.run_git(root, "add", "example.txt")
        self.run_git(root, "commit", "-qm", "fixture revision")
        (root / "untracked.txt").write_text("do not list this", encoding="utf-8")
        review = self.run_tool("draft", "--repo", root, "--base", task["base_commit"], "--title", "Edit fixture")
        self.assertEqual(review["files"], [{"status": "M", "path": "example.txt"}])
        self.assertFalse(review["pushed"])
        self.assertFalse(review["pull_request_created"])
        self.assertFalse(review["includes_uncommitted_changes"])
        self.assertIn("Not recorded", review["body_markdown"])


if __name__ == "__main__":
    unittest.main()
