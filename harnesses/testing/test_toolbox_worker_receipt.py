"""Synthetic worker receipt checks."""
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "testing" / "toolbox-worker-receipt.py"
SPEC = importlib.util.spec_from_file_location("worker_receipt", SCRIPT)
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dir = self.root / "receipts"
        self.dir.mkdir()
        self.receipt = self.dir / "test.json"
        self.request = self.root / "request.json"
        self.src = self.root / "source.txt"
        self.dst = self.root / "result.json"
        self.src.write_bytes(b"synthetic confidential marker")
        self.dst.write_bytes(b"synthetic result")
        self.ask = {"schema": 1, "source": "commit:123", "effects": "read_only",
                    "tool": {"name": "checker", "version": "1", "sha256": "a" * 64},
                    "inputs": {"source.txt": hashlib.sha256(self.src.read_bytes()).hexdigest()},
                    "output": "result.json"}
        self.record = {**self.ask, "status": "passed", "duration_ms": 400,
                       "output": {"name": "result.json", "sha256": hashlib.sha256(
                           self.dst.read_bytes()).hexdigest()}}
        self.write()

    def write(self):
        self.request.write_text(json.dumps(self.ask), encoding="utf-8")
        self.receipt.write_text(json.dumps(self.record), encoding="utf-8")

    def run_cmd(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = APP.main([*map(str, args), "--root", str(self.root)])
        self.assertNotIn("confidential", out.getvalue())
        return rc, json.loads(out.getvalue())

    def check(self, *extra):
        return self.run_cmd("check", self.receipt, self.request, *extra)

    def test_exact_hit_and_no_change(self):
        before = {p.name: p.read_bytes() for p in [self.receipt, self.request, self.src, self.dst]}
        rc, data = self.check()
        self.assertEqual((rc, data["status"]), (0, "hit"))
        self.assertFalse(data["writes"])
        self.assertEqual(before, {p.name: p.read_bytes() for p in
                                  [self.receipt, self.request, self.src, self.dst]})

    def test_stale_and_tool_identity(self):
        self.dst.write_bytes(b"different")
        self.assertEqual(self.check()[1]["reason"], "output_evidence_mismatch")
        self.src.write_bytes(b"different input")
        self.assertEqual(self.check()[1]["reason"], "input_evidence_mismatch")
        self.ask["tool"] = {**self.ask["tool"], "version": "2"}
        self.write()
        self.assertEqual(self.check()[1]["reason"], "tool_mismatch")

    def test_nonpassing_and_mutating_rejected(self):
        self.record["status"] = "failed"
        self.write()
        self.assertEqual(self.check()[1]["reason"], "receipt_not_passed")
        self.record["effects"] = "external"
        self.write()
        self.assertEqual(self.check()[0], 2)

    def test_named_output_root(self):
        second = self.root / "output"
        second.mkdir()
        self.dst.rename(second / "result.json")
        self.assertEqual(self.check()[0], 1)
        self.assertEqual(self.check("--output-root", second)[0], 0)

    def test_duplicate_json_and_wrong_path_fail(self):
        self.request.write_text('{"schema":1,"schema":1}', encoding="utf-8")
        self.assertEqual(self.check()[0], 2)
        self.ask["output"] = "../result.json"
        self.write()
        self.assertEqual(self.check()[0], 2)

    def test_stats_does_not_invent_rates(self):
        (self.dir / "failed.json").write_text(json.dumps({**self.record, "status": "failed",
                                                         "duration_ms": 20}), encoding="utf-8")
        (self.dir / "invalid.json").write_text("{", encoding="utf-8")
        self.dst.write_bytes(b"stale")
        rc, data = self.run_cmd("stats", self.dir)
        self.assertEqual(rc, 0)
        self.assertEqual(data["counts"], {"passed": 0, "failed": 1, "not_run": 0,
                                          "stale": 1, "invalid": 1})
        self.assertEqual(data["observed_duration_ms"], 420)
        empty = self.root / "empty"
        empty.mkdir()
        rc, data = self.run_cmd("stats", empty)
        self.assertEqual(rc, 0)
        self.assertEqual(data["observed_duration_ms"], 0)
        self.assertNotIn("rate", data)


if __name__ == "__main__":
    unittest.main()
