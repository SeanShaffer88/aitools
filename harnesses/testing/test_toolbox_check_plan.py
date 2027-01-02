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
        self.assertTrue(run.stdout, run.stderr)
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

    def use_windows_starter(self, *, required=False):
        starter = TOOL.parents[2] / "fixtures/testing/toolbox-check-plan/starter.json"
        self.rules.write_bytes(starter.read_bytes())
        if required:
            recipe = json.loads(self.rules.read_text(encoding="utf-8"))
            selected = [row for row in recipe["checks"] if row["id"] == "windows-setup-preflight"]
            self.assertEqual(len(selected), 1)
            selected[0]["always"] = True
            self.rules.write_text(json.dumps(recipe), encoding="utf-8")

    def add_windows_activation(self):
        relative = "scripts/windows/activate.ps1"
        path = self.repo / relative
        path.parent.mkdir(parents=True)
        path.write_text("# synthetic activation fixture; never executed\n", encoding="utf-8")
        self.git("add", "--", relative)
        return relative

    def assert_no_gate_ran(self, data):
        self.assertFalse(data["checks_ran"])
        self.assertFalse(data["release_requirements_waived"])

    def test_windows_setup_change_selects_manual_check_before_source_and_release(self):
        self.use_windows_starter()
        relative = self.add_windows_activation()
        extras = ["scripts/windows/launch.py", "scripts/windows/metadata.py",
                  "scripts/windows/metadata-contract.json"]
        for path in extras:
            (self.repo / path).write_text("synthetic inert fixture\n", encoding="utf-8")
        self.git("add", "--", *extras)
        self.git("commit", "-qm", "synthetic setup change")
        data = self.call()
        self.assertEqual([row["id"] for row in data["checks"]],
                         ["windows-setup-preflight", "source", "release"])
        check = data["checks"][0]
        self.assertEqual(check["kind"], "manual")
        self.assertEqual(check["rank"], 5)
        self.assertFalse(check["always"])
        self.assertEqual(check["matched_count"], 4)
        self.assertEqual(check["matched_paths"], sorted([relative, *extras]))
        self.assert_no_gate_ran(data)

    def test_windows_setup_unknown_change_still_requests_review(self):
        self.use_windows_starter()
        self.add_windows_activation()
        (self.repo / "unknown.xyz").write_text("synthetic unknown\n", encoding="utf-8")
        self.git("add", "--", "unknown.xyz")
        self.git("commit", "-qm", "synthetic unknown setup change")
        data = self.call(code=1)
        self.assertEqual(data["status"], "review_required")
        self.assertEqual(data["unmatched_paths"], ["unknown.xyz"])
        self.assertEqual([row["id"] for row in data["checks"]],
                         ["windows-setup-preflight", "source", "release"])
        self.assert_no_gate_ran(data)

    def test_windows_setup_generic_starter_docs_and_empty_scope(self):
        self.use_windows_starter()
        empty = self.call()
        self.assertEqual(empty["changed_count"], 0)
        self.assertEqual([row["id"] for row in empty["checks"]], ["release"])
        self.assert_no_gate_ran(empty)
        (self.repo / "README.md").write_text("synthetic docs\n", encoding="utf-8")
        self.git("add", "--", "README.md")
        self.git("commit", "-qm", "synthetic docs change")
        docs = self.call()
        self.assertEqual([row["id"] for row in docs["checks"]], ["docs", "release"])
        self.assert_no_gate_ran(docs)

    def test_windows_setup_required_recipe_retains_check_for_docs_and_empty(self):
        self.use_windows_starter(required=True)
        empty = self.call()
        self.assertEqual([row["id"] for row in empty["checks"]],
                         ["windows-setup-preflight", "release"])
        self.assertTrue(empty["checks"][0]["always"])
        self.assertEqual(empty["checks"][0]["matched_count"], 0)
        self.assert_no_gate_ran(empty)
        (self.repo / "README.md").write_text("synthetic docs\n", encoding="utf-8")
        self.git("add", "--", "README.md")
        self.git("commit", "-qm", "synthetic docs change")
        docs = self.call()
        self.assertEqual([row["id"] for row in docs["checks"]],
                         ["windows-setup-preflight", "docs", "release"])
        self.assert_no_gate_ran(docs)

    def test_invalid_recipe_cannot_supply_a_command(self):
        data = json.loads(self.rules.read_text())
        data["checks"][0]["command"] = "unwanted command"
        self.rules.write_text(json.dumps(data), encoding="utf-8")
        refusal = self.call(code=2)
        self.assertEqual(refusal["status"], "refused")
        self.assertFalse(refusal["checks_ran"])


    def make_coverage_fixture(self):
        self.git("mv", "--", "setup.iss", "README.md")
        (self.repo / "generated.md").write_text("generated fixture\n", encoding="utf-8")
        (self.repo / "unknown.xyz").write_text("$(touch NEVER_EXECUTE)\n", encoding="utf-8")
        self.git("add", "--", "generated.md", "unknown.xyz")
        self.git("commit", "-qm", "coverage fixture")
        data = self.call("--coverage", code=1)["coverage"]
        return data

    def write_review(self, coverage, entries):
        keys = ("schema_version", "base_commit", "head_commit", "recipe_sha256", "change_manifest_sha256")
        request = {key: coverage[key] for key in keys}
        request["entries"] = entries
        path = self.root / "review.json"
        path.write_text(json.dumps(request), encoding="utf-8")
        return path

    def test_coverage_rename_add_unknown_and_explicit_reasons(self):
        data = self.make_coverage_fixture()
        rows = {x["path"]: x for x in data["entries"]}
        self.assertEqual(set(rows), {"setup.iss", "README.md", "generated.md", "unknown.xyz"})
        self.assertEqual(rows["setup.iss"]["rename_peer"], "README.md")
        self.assertIsNone(rows["setup.iss"]["after"])
        self.assertIsNone(rows["README.md"]["before"])
        self.assertEqual(rows["unknown.xyz"]["mapping"], "unmapped")
        self.assertEqual(rows["unknown.xyz"]["state"], "unknown")
        self.assertFalse(data["semantic_review_verified"])
        request = self.write_review(data, [
            {"path": "setup.iss", "state": "reviewed", "reason": "Old name inspected", "lines": [
                {"side": "before", "start": 1, "end": 1, "check_id": "installer"}]},
            {"path": "README.md", "state": "reviewed", "reason": "New name inspected", "lines": [
                {"side": "after", "start": 1, "end": 1, "check_id": "docs"}]},
            {"path": "generated.md", "state": "generated", "reason": "Not reviewed", "lines": []},
            {"path": "unknown.xyz", "state": "excluded", "reason": "Needs separate review", "lines": []},
        ])
        result = self.call("--review-evidence", str(request), code=1)
        rows = {x["path"]: x for x in result["coverage"]["entries"]}
        self.assertTrue(rows["setup.iss"]["lines"][0]["line_bounds_checked"])
        self.assertEqual(rows["generated.md"]["state"], "generated")
        self.assertEqual(rows["unknown.xyz"]["state"], "excluded")
        self.assertFalse(result["coverage"]["declared_coverage_complete"])
        self.assertFalse(result["release_requirements_waived"])
        self.assertIn("release", [x["id"] for x in result["checks"]])
        self.assertFalse((self.repo / "NEVER_EXECUTE").exists())

    def test_complete_delete_and_add_coverage_still_not_quality_or_gate(self):
        self.git("rm", "--", "setup.iss")
        (self.repo / "new.md").write_text("first\nsecond\n", encoding="utf-8")
        self.git("add", "--", "new.md")
        self.git("commit", "-qm", "delete and add")
        coverage = self.call("--coverage", code=1)["coverage"]
        rows = {x["path"]: x for x in coverage["entries"]}
        self.assertEqual(rows["setup.iss"]["change"], "D")
        self.assertEqual(rows["new.md"]["change"], "A")
        request = self.write_review(coverage, [
            {"path": "setup.iss", "state": "reviewed", "reason": "Removal inspected", "lines": [
                {"side": "before", "start": 1, "end": 1, "check_id": "installer"}]},
            {"path": "new.md", "state": "reviewed", "reason": "Addition inspected", "lines": [
                {"side": "after", "start": 2, "end": 2, "check_id": "docs"}]},
        ])
        result = self.call("--review-evidence", str(request))
        self.assertTrue(result["coverage"]["declared_coverage_complete"])
        self.assertFalse(result["coverage"]["semantic_review_verified"])
        self.assertFalse(result["checks_ran"])
        self.assertFalse(result["release_requirements_waived"])
        self.assertIn("release", [x["id"] for x in result["checks"]])
        # A working-tree edit cannot change saved source evidence.
        (self.repo / "new.md").write_text("local edit", encoding="utf-8")
        self.assertEqual(self.call("--review-evidence", str(request))["coverage"], result["coverage"])

    def test_stale_and_malformed_coverage_refused(self):
        data = self.make_coverage_fixture()
        row = {"path": "README.md", "state": "reviewed", "reason": "inspected", "lines": [
            {"side": "after", "start": 2, "end": 2, "check_id": "docs"}]}
        request = self.write_review(data, [row])
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")
        row["lines"][0].update(start=1, end=1, check_id="installer")
        self.write_review(data, [row])
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")
        row["lines"][0]["check_id"] = "docs"
        self.write_review(data, [row, row])
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")
        self.write_review(data, [row])
        content = json.loads(request.read_text())
        content["change_manifest_sha256"] = "0" * 64
        request.write_text(json.dumps(content), encoding="utf-8")
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")
        self.write_review(data, [row])
        self.git("commit", "--allow-empty", "-qm", "new head")
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")

    def test_coverage_refuses_binary_bad_reason_and_stale_recipe(self):
        (self.repo / "data.md").write_bytes(b"\x00\x01\xff")
        self.git("add", "--", "data.md")
        self.git("commit", "-qm", "binary fixture")
        # If an external diff were launched, this nonexistent program would fail.
        self.git("config", "diff.external", "must-not-run-fixture-command")
        coverage = self.call("--coverage", code=1)["coverage"]
        self.assertEqual(self.call("--coverage", code=1)["coverage"], coverage)
        row = {"path": "data.md", "state": "reviewed", "reason": "binary inspected", "lines": [
            {"side": "after", "start": 1, "end": 1, "check_id": "docs"}]}
        request = self.write_review(coverage, [row])
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")
        row.update(state="skipped", reason="", lines=[])
        self.write_review(coverage, [row])
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")
        row["reason"] = "Binary requires another reviewer"
        self.write_review(coverage, [row])
        result = self.call("--review-evidence", str(request), code=1)
        self.assertEqual(result["coverage"]["entries"][0]["state"], "skipped")
        self.rules.write_text(self.rules.read_text() + "\n", encoding="utf-8")
        self.assertEqual(self.call("--review-evidence", str(request), code=2)["status"], "refused")
    def test_no_change_coverage_does_not_run_release_gate(self):
        result = self.call("--coverage")
        self.assertEqual(result["coverage"]["entries"], [])
        self.assertFalse(result["checks_ran"])
        self.assertEqual([x["id"] for x in result["checks"]], ["release"])


if __name__ == "__main__":
    unittest.main()
