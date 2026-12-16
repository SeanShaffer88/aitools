import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-metrics.py"


class Metrics(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.audit = self.root / "audit"
        self.audit.mkdir()

    def write(self, path, body):
        data = json.dumps(body).encode()
        path.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def call(self, *flags):
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--audit-root", str(self.audit),
                            *flags], capture_output=True, timeout=10)
        self.assertNotIn("secret", p.stdout.decode() + p.stderr.decode())
        return p.returncode, json.loads(p.stdout)

    def run_record(self, number, finish=None):
        job = self.audit / ("run-" + f"{number:032x}")
        job.mkdir()
        self.write(job / "start.json", {"kind": "tool-start", "tool": "secret"})
        self.write(job / "prompt.json", {"prompt": "secret"})
        if finish:
            self.write(job / "finish.json", {"kind": "tool-finish", **finish})

    def test_counts_and_elapsed_but_no_implied_fix(self):
        self.run_record(1, dict(status="finished", exit_code=0, elapsed_ms=5))
        self.run_record(2, dict(status="timed_out", exit_code=124, elapsed_ms=25))
        self.run_record(3)
        code, doc = self.call()
        self.assertEqual(code, 0)
        self.assertEqual(doc["invocations"],
                         dict(started=3, finished=1, zero_exit=1, nonzero_exit=0, refused=0,
                              timed_out=1, incomplete=1, invalid=0, elapsed_ms=30))
        self.assertIsNone(doc["fixes"]["success_fraction"])

    def test_reviewed_receipts_bound_by_hash(self):
        index = self.root / "index.json"
        entries = {}
        for n, verdict in enumerate(("passed", "failed")):
            name = "receipt-" + f"{n:032x}" + ".json"
            entries[name] = self.write(self.root / name, dict(schema=1, baseline_sha256="b"*64,
                candidate_sha256=str(n)*64, check_sha256="c"*64, baseline="failed",
                candidate=verdict))
        self.write(index, dict(schema=1, receipts=entries))
        self.assertEqual(self.call("--fix-index", str(index))[1]["fixes"],
                         dict(reviewed=2, passed=1, failed=1, success_fraction=0.5))
        (self.root / name).write_text('{"message":"secret"}')
        self.assertEqual(self.call("--fix-index", str(index))[0], 2)

    def test_invalid_audit_rows_do_not_leak(self):
        self.run_record(1, dict(status="finished", exit_code=0, elapsed_ms="secret"))
        self.assertEqual(self.call()[1]["invocations"]["invalid"], 1)


if __name__ == "__main__":
    unittest.main()
