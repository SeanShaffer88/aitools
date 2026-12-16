"""Verify that the Toolbox uses equal Git revisions and retains required checks."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-check-plan.py"


@unittest.skipUnless(shutil.which("git"), "Git required")
class CheckPlanTests(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory(prefix="toolbox check plan ")
        self.addCleanup(box.cleanup)
        self.root = Path(box.name).resolve()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
        (self.repo / "setup.iss").write_text("an installer fixture\n", encoding="utf-8")
        self.git("add", "--", "setup.iss")
        self.git("commit", "-qm", "base test")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.rules = self.root / "rules.json"
        self.rules.write_text(json.dumps({"schema_version": 1, "checks": [
            {"id": "docs", "label": "Check text", "kind": "automatic", "rank": 10,
             "always": False, "patterns": ["*.md"]},
            {"id": "installer", "label": "Run installer checks", "kind": "manual", "rank": 20,
             "always": False, "patterns": ["*.iss"]},
            {"id": "release", "label": "Release requirements", "kind": "release", "rank": 90,
             "always": True, "patterns": []},
        ]}), encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], capture_output=True,
                              text=True, check=True, timeout=15).stdout

    def call(self, *args, code=0):
        run = subprocess.run([sys.executable, "-B", str(TOOL), "--repo", str(self.repo),
                              "--base", self.base, "--recipe", str(self.rules), *args],
                             capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
        return json.loads(run.stdout)

    def test_rename_keeps_both_checks_and_release(self):
        self.git("mv", "--", "setup.iss", "README.md")
        self.git("commit", "-qm", "rename fixture")
        (self.repo / "untracked.txt").write_text("not committed", encoding="utf-8")
        before = self.git("status", "--porcelain")
        data = self.call()
        self.assertEqual([x["id"] for x in data["checks"]], ["docs", "installer", "release"])
        self.assertEqual(data["changed_count"], 2)
        self.assertFalse(data["checks_ran"])
        self.assertFalse(data["includes_uncommitted"])
        self.assertFalse(data["release_requirements_waived"])
        self.assertEqual(self.git("status", "--porcelain"), before)

    def test_unknown_change_keeps_release_and_requests_review(self):
        (self.repo / "new.xyz").write_text("unmapped fixture", encoding="utf-8")
        self.git("add", "--", "new.xyz")
        self.git("commit", "-qm", "unmapped fixture")
        data = self.call(code=1)
        self.assertEqual(data["status"], "review_required")
        self.assertEqual(data["unmatched_paths"], ["new.xyz"])
        self.assertEqual([row["id"] for row in data["checks"]], ["release"])

    def test_empty_change_is_not_a_pass_for_a_release(self):
        data = self.call()
        self.assertEqual(data["changed_count"], 0)
        self.assertEqual([row["id"] for row in data["checks"]], ["release"])
        self.assertFalse(data["checks_ran"])

    def test_invalid_recipe_cannot_supply_a_command(self):
        data = json.loads(self.rules.read_text())
        data["checks"][0]["command"] = "unwanted command"
        self.rules.write_text(json.dumps(data), encoding="utf-8")
        refusal = self.call(code=2)
        self.assertEqual(refusal["status"], "refused")
        self.assertFalse(refusal["checks_ran"])


if __name__ == "__main__":
    unittest.main()
