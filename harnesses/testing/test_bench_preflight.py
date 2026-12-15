"""Run the CLI against synthetic target facts; host counters are real."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools/testing/test-bench-preflight.py"
SAMPLE = ROOT / "fixtures/testing/bench-running-not-responsive.json"


class TestBench(unittest.TestCase):
    def test_cli(self):
        now = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
        sample = json.loads(SAMPLE.read_text())
        ready = dict(sample, responded=True, observed_at=now)
        android = dict(ready, kind="android-emulator", state="attached",
                       method="read-only-android-probe")
        cases = [
            ("ready", ready, "virtualbox", 0),
            ("stalled", dict(ready, responded=False), "virtualbox", 1),
            ("running only", dict(ready, method="inventory"), "virtualbox", 1),
            ("stale", sample, "virtualbox", 1),
            ("busy", dict(ready, reservation="owned"), "virtualbox", 1),
            ("wrong target", dict(ready, target="different"), "virtualbox", 1),
            ("wrong kind", ready, "android-emulator", 1),
            ("stopped", dict(ready, state="off"), "virtualbox", 1),
            ("android", android, "android-emulator", 0),
            ("android unknown", dict(android, responded=False), "android-emulator", 1),
            ("invalid", dict(ready, responded="true"), "virtualbox", 1),
            ("duplicate", '{"target":"one","target":"two"}', "virtualbox", 1),
            ("missing", None, "virtualbox", 1),
            ("low headroom", ready, "virtualbox", 1),
        ]
        for label, data, kind, expected in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as folder:
                facts = Path(folder) / "facts.json"
                if data is not None:
                    facts.write_text(data if isinstance(data, str) else json.dumps(data),
                                     encoding="utf-8")
                run = subprocess.run([sys.executable, str(TOOL), "--kind", kind,
                                      "--target", "synthetic-vm", "--facts", str(facts),
                                      "--disk-path", folder, "--min-ram-mib",
                                      "999999999" if label == "low headroom" else "1",
                                      "--min-disk-mib", "1"],
                                     capture_output=True, text=True, timeout=10)
                self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
                result = json.loads(run.stdout)
                self.assertIs(result["ready"], expected == 0)
                if label == "stalled":
                    self.assertTrue(result["checks"]["target_state"]["pass"])
                    self.assertFalse(result["checks"]["response"]["pass"])


if __name__ == "__main__":
    unittest.main()
