"""Cross-host safety tests for Toolbox draft review, without a model call."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest import mock

CLI = Path(__file__).resolve().parents[2] / "tools" / "testing" / "toolbox-draft-review.py"
GIT = shutil.which("git")


@unittest.skipUnless(GIT, "Git is required for draft review fixtures")
class DraftReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="toolbox draft fixture ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.workspace = self.root / "candidate"
        self.env = os.environ.copy()
        for key in list(self.env):
            if key.upper() in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                                "GIT_OBJECT_DIRECTORY", "GIT_CONFIG_COUNT", "GIT_CONFIG_PARAMETERS"}:
                self.env.pop(key)
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_TERMINAL_PROMPT="0")
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        (self.repo / "review.py").write_bytes(b"x = 1\n")
        (self.repo / "private.py").write_bytes(b"y = 2\n")
        self.git("add", "--", "review.py", "private.py")
        self.git("commit", "-m", "fixture")
        self.git("worktree", "add", "-b", "toolbox/review", str(self.workspace))
        self.runner = self.root / "dev_helper.py"
        self.marker = self.root / "runner-called"
        # Any attempt to import or execute this synthetic runner violates the tested path.
        self.runner.write_text("from pathlib import Path\nPath(" + repr(str(self.marker))
                               + ").touch()\nraise RuntimeError('unexpected runner')\n", encoding="utf-8")
        self.policy = self.root / "policy.json"
        self.policy.write_text(json.dumps({"schema": 1, "root": str(self.workspace),
                                           "read": ["review.py"]}), encoding="utf-8")

    def git(self, *args, cwd=None):
        return subprocess.run([GIT, *args], cwd=cwd or self.repo, env=self.env,
                              text=True, capture_output=True, check=True, timeout=20).stdout

    def run_review(self, *extra, workspace=None, file="review.py"):
        return subprocess.run([sys.executable, "-B", str(CLI), "--workspace",
                               str(workspace or self.workspace), "--runner", str(self.runner),
                               "--policy", str(self.policy), "--file", file, "--task",
                               "Change a synthetic assignment.", *extra], env=self.env,
                              text=True, encoding="utf-8", capture_output=True, timeout=30)

    def plan(self):
        proc = self.run_review()
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "planned")
        self.assertRegex(payload["plan_sha256"], r"\A[0-9a-f]{64}\Z")
        return payload["plan_sha256"]

    def assert_refused(self, proc):
        self.assertEqual(proc.returncode, 2, proc.stderr or proc.stdout)
        self.assertFalse(self.marker.exists(), "refusal started the draft runner")

    def test_preview_is_read_only(self):
        before = (self.workspace / "review.py").read_bytes()
        self.assertEqual(self.plan(), self.plan())
        self.assertEqual((self.workspace / "review.py").read_bytes(), before)
        self.assertEqual(self.git("status", "--porcelain", cwd=self.workspace), "")
        self.assertFalse(self.marker.exists())

    def test_wrong_digest_refused_before_model(self):
        self.plan()
        self.assert_refused(self.run_review("--run", "--approve-sha256", "0" * 64))

    def test_stale_digest_refused_after_new_commit(self):
        prior = self.plan()
        self.git("commit", "--allow-empty", "-m", "new fixture revision", cwd=self.workspace)
        self.assertNotEqual(prior, self.plan())
        self.assert_refused(self.run_review("--run", "--approve-sha256", prior))

    def test_dirty_worktree_is_refused(self):
        (self.workspace / "review.py").write_bytes(b"x = 2\n")
        self.assert_refused(self.run_review())

    def test_disallowed_file_is_refused(self):
        self.assert_refused(self.run_review(file="private.py"))

    def test_wrong_branch_is_refused(self):
        self.git("switch", "-c", "ordinary-fixture-branch", cwd=self.workspace)
        self.assert_refused(self.run_review())


    def load_coordinator(self):
        spec = importlib.util.spec_from_file_location("tested_draft_review", CLI)
        mod = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "path", [str(CLI.parent), *sys.path]):
            spec.loader.exec_module(mod)
        return mod

    def test_order_is_draft_then_exact_check(self):
        mod = self.load_coordinator()
        args = SimpleNamespace(workspace=self.workspace, runner=self.runner, policy=self.policy,
                               file="review.py", task="Change the fixture", context=[],
                               approve_sha256=None)
        plan = mod.make_plan(args)
        args.approve_sha256 = plan["plan_sha256"]
        output = self.root / "jobs" / "draft-fixture" / "proposal.patch"
        output.parent.mkdir(parents=True)
        output.write_text("synthetic patch was checked", encoding="utf-8")
        def child(script, flags):
            if script == "toolbox-model-draft.py":
                return 0, {"status": "draft", "patch": str(output)}
            self.assertEqual(script, "toolbox-patch-check.py")
            self.assertEqual(flags[-4:], ["--allow", "review.py", "--max-offset", 0])
            return 0, {"status": "review_only", "originals_modified": False,
                       "targets": [{"file": "review.py", "hunks": []}]}
        before = (self.workspace / "review.py").read_bytes()
        with mock.patch.object(mod, "read_subcommand", side_effect=child) as calls:
            result, code = mod.run_review(args, plan)
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "review_only")
        self.assertFalse(result["patch_applied"])
        self.assertEqual(calls.call_count, 2)
        self.assertEqual((self.workspace / "review.py").read_bytes(), before)

    def test_work_area_change_stops_before_check(self):
        mod = self.load_coordinator()
        args = SimpleNamespace(workspace=self.workspace, runner=self.runner, policy=self.policy,
                               file="review.py", task="Change the fixture", context=[],
                               approve_sha256=None)
        plan = mod.make_plan(args)
        args.approve_sha256 = plan["plan_sha256"]
        def child(script, flags):
            self.assertEqual(script, "toolbox-model-draft.py")
            (self.workspace / "review.py").write_bytes(b"outside writer\n")
            return 0, {"status": "draft", "patch": "not-used"}
        with mock.patch.object(mod, "read_subcommand", side_effect=child) as calls:
            result, code = mod.run_review(args, plan)
        self.assertEqual(code, 1)
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(calls.call_count, 1)

if __name__ == "__main__":
    unittest.main()
