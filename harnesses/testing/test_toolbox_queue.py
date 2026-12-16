import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-queue.py"


class Queue(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        base = Path(box.name).resolve()
        self.root = base / "project"
        self.state = base / "state"
        self.cache = base / "cache"
        for directory in (self.root, self.state, self.cache):
            directory.mkdir()
        self.queue = base / "graph.json"
        self.source = self.root / "sample.py"
        self.source.write_text("answer = 42\n")
        self.manifest("syntax.json", "python-parse", {"file": "sample.py"})
        self.manifest("text.json", "text-check",
                      {"file": "sample.py", "kind": "once", "text": "answer = 42"})
        self.graph = [
            {"id": "check-print", "manifest": "text.json", "needs": ["syntax"], "estimate_seconds": 2},
            {"id": "syntax", "manifest": "syntax.json", "needs": [], "estimate_seconds": 1}]
        self.save_graph()

    def manifest(self, name, kind, options):
        (self.root / name).write_text(json.dumps({"schema": 1, "allow": ["sample.py"],
            "jobs": [{"id": "check", "kind": kind, "options": options}]}), encoding="utf-8")

    def save_graph(self, offset=10):
        expiry = (datetime.now(timezone.utc) + timedelta(minutes=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.queue.write_text(json.dumps({"schema": 1, "expires_utc": expiry, "stages": self.graph}))

    def call(self, *args):
        p = subprocess.run([sys.executable, "-B", str(TOOL), str(self.queue), "--root", str(self.root),
                            "--state-dir", str(self.state), "--cache-dir", str(self.cache), *args],
                           capture_output=True, timeout=20)
        return p.returncode, json.loads(p.stdout)

    def approve(self):
        code, plan = self.call()
        self.assertEqual((code, plan["status"]), (0, "planned"))
        self.assertEqual([x["id"] for x in plan["stages"]], ["syntax", "check-print"])
        self.assertEqual(plan["estimated_seconds"], 3)
        return "--execute", "--approve-sha256", plan["plan_sha256"]

    def test_dependency_order_cache_receipt_and_no_write(self):
        original = self.source.read_bytes()
        approved = self.approve()
        self.assertFalse(list(self.state.iterdir()))
        rc, result = self.call(*approved)
        self.assertEqual((rc, result["status"]), (0, "passed"))
        self.assertEqual([x["status"] for x in result["stages"]], ["passed", "passed"])
        self.assertEqual(self.call(*approved)[1]["stages"][0]["cached_checks"], 1)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(len(list(self.state.glob("queue-*.json"))), 2)
        self.assertFalse((self.state / "queue.running").exists())

    def test_failed_stage_stops_dependent_and_leaves_files(self):
        self.source.write_text("answer =\n")
        original = self.source.read_bytes()
        rc, result = self.call(*self.approve())
        self.assertEqual((rc, result["status"]), (1, "failed"))
        self.assertEqual([x["status"] for x in result["stages"]], ["failed", "not_run"])
        self.assertEqual(self.source.read_bytes(), original)

    def test_new_input_and_existing_lease_refuse(self):
        old = self.approve()
        self.source.write_text("answer = 41\n")
        self.assertEqual(self.call(*old)[0], 2)
        fresh = self.approve()
        (self.state / "queue.running").write_text("another owner")
        self.assertEqual(self.call(*fresh)[0], 2)
        self.assertFalse(list(self.state.glob("queue-*.json")))

    def test_cycle_expiry_and_proposal_refuse(self):
        self.graph[1]["needs"] = ["check-print"]
        self.save_graph()
        self.assertEqual(self.call()[0], 2)
        self.graph[1]["needs"] = []
        self.save_graph(-1)
        self.assertEqual(self.call()[0], 2)
        self.save_graph()
        self.manifest("syntax.json", "text-proposal", {"file": "sample.py", "old": "42", "new": "41"})
        self.assertEqual(self.call()[0], 2)


if __name__ == "__main__":
    unittest.main()
