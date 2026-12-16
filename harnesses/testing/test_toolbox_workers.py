"""Exercise real, fixed worker subprocesses without asking a model to run."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-workers.py"


class WorkerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.cache = self.base / "cache"
        self.cache.mkdir()
        self.one = self.root / "message.txt"
        self.one.write_text("the old words\n", encoding="utf-8")
        self.two = self.root / "sample.py"
        self.two.write_text("answer = 42\n", encoding="utf-8")
        self.manifest = self.base / "jobs.json"
        self.jobs = [
            {"id": "edit", "kind": "text-proposal",
             "options": {"file": "message.txt", "old": "old", "new": "new"}},
            {"id": "check", "kind": "python-parse", "options": {"file": "sample.py"}},
        ]
        self.write_jobs()

    def write_jobs(self, allowed=("message.txt", "sample.py")):
        self.manifest.write_text(json.dumps({"schema": 1, "allow": list(allowed), "jobs": self.jobs}),
                                 encoding="utf-8")

    def call(self, *args, wanted=0):
        x = subprocess.run([sys.executable, "-B", str(TOOL), str(self.manifest), "--root", str(self.root),
                            "--workers", "2", *map(str, args)], capture_output=True, text=True, timeout=20)
        self.assertEqual(x.returncode, wanted, (x.stdout, x.stderr))
        return json.loads(x.stdout)

    def execute(self, *extra, wanted=0):
        plan = self.call(*extra)
        return self.call(*extra, "--execute", "--approve-sha256", plan["plan_sha256"], wanted=wanted)

    def test_parallel_proposal_preserves_originals(self):
        original = self.one.read_bytes()
        review = self.execute()
        self.assertEqual(review["status"], "review_only")
        self.assertFalse(review["model_called"])
        self.assertEqual([r["status"] for r in review["jobs"]], ["passed", "passed"])
        self.assertIn("new words", review["jobs"][0]["proposal"]["text"])
        self.assertEqual(self.one.read_bytes(), original)

    def test_failed_check_discards_proposal(self):
        self.two.write_text("def fail(:\n", encoding="utf-8")
        report = self.execute(wanted=1)
        self.assertEqual(report["status"], "discarded")
        self.assertEqual(report["jobs"][1]["status"], "failed")
        self.assertTrue(all(r["proposal"] is None for r in report["jobs"]))
        self.assertIn("old", self.one.read_text())

    def test_conflict_refuses_before_cache_or_processes(self):
        self.jobs[1] = {"id": "check", "kind": "text-check",
                        "options": {"file": "message.txt", "kind": "once", "text": "old"}}
        self.write_jobs()
        error = self.call("--cache-dir", self.cache, wanted=2)
        self.assertIn("conflicting", error["reason"])
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_stale_approval_does_not_execute(self):
        plan = self.call()
        self.two.write_text("answer = 7\n", encoding="utf-8")
        refused = self.call("--execute", "--approve-sha256", plan["plan_sha256"], wanted=2)
        self.assertIn("does not match", refused["reason"])

    def test_cache_is_only_used_for_unchanged_passed_checks(self):
        before = self.call("--cache-dir", self.cache)
        self.assertEqual(list(self.cache.iterdir()), [])
        a = self.call("--cache-dir", self.cache, "--execute", "--approve-sha256", before["plan_sha256"])
        self.assertEqual([r["cached"] for r in a["jobs"]], [False, False])
        self.assertEqual(len(list(self.cache.glob("*.json"))), 1)
        b = self.execute("--cache-dir", self.cache)
        self.assertEqual([r["cached"] for r in b["jobs"]], [False, True])
        self.two.write_text("answer = 8\n", encoding="utf-8")
        c = self.execute("--cache-dir", self.cache)
        self.assertEqual([r["cached"] for r in c["jobs"]], [False, False])

    def test_receipt_validates_and_does_not_export_proposal(self):
        receipts = self.base / "receipts"
        receipts.mkdir()
        preview = self.call("--receipt-dir", receipts)
        self.assertFalse(list(receipts.iterdir()))
        batch = self.call("--receipt-dir", receipts, "--execute", "--approve-sha256", preview["plan_sha256"])
        folder = Path(batch["receipt_folder"])
        self.assertFalse((folder / "receipts" / "edit.json").exists())
        cmd = [sys.executable, "-B", str(TOOL.parent / "toolbox-worker-receipt.py"),
               "check", str(folder / "receipts/check.json"), str(folder / "requests/check.json"),
               "--root", str(self.root), "--output-root", str(folder / "outputs")]
        validation = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        self.assertEqual(validation.returncode, 0, (validation.stdout, validation.stderr))
        self.two.write_text("answer = 7\n", encoding="utf-8")
        stale = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        self.assertEqual(stale.returncode, 1, (stale.stdout, stale.stderr))


    def test_file_outside_allow_list_and_unsafe_path(self):
        self.write_jobs(allowed=("message.txt",))
        self.assertIn("approved file list", self.call(wanted=2)["reason"])
        self.jobs[0]["options"]["file"] = "../secrets"
        self.write_jobs(allowed=("../secrets", "sample.py"))
        self.assertIn("unsafe", self.call(wanted=2)["reason"])


if __name__ == "__main__":
    unittest.main()
