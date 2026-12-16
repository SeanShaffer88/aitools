from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
import unittest

PATH = Path(__file__).resolve().parents[2] / "tools" / "testing" / "toolbox_worker_builtin.py"
spec = spec_from_file_location("toolbox_worker_builtin", PATH)
app = module_from_spec(spec)
spec.loader.exec_module(app)


class WorkerTests(unittest.TestCase):
    def dispatch(self, kind, text, **options):
        raw = json.dumps({"schema": 1, "kind": kind, "inputs": {"src/a.py": text},
                          "options": {"file": "src/a.py", **options}}).encode()
        code, wire = app.dispatch(raw)
        return code, json.loads(wire)

    def test_check(self):
        self.assertEqual(self.dispatch("text-check", "example", kind_="unused")[0], 2)
        packet = {"schema": 1, "kind": "text-check", "inputs": {"a.txt": "aaaa"},
                  "options": {"file": "a.txt", "kind": "once", "text": "aaa"}}
        self.assertEqual(app.dispatch(json.dumps(packet).encode())[0], 1)
        packet["options"].update(kind="absent", text="b")
        self.assertEqual(app.dispatch(json.dumps(packet).encode())[0], 0)

    def test_proposal_unique_only(self):
        code, body = self.dispatch("text-proposal", "one café", old="one", new="two")
        self.assertEqual(code, 0)
        self.assertEqual(body["proposal"], {"file": "src/a.py", "text": "two café"})
        self.assertEqual(self.dispatch("text-proposal", "aaa", old="aa", new="b")[0], 1)
        self.assertEqual(self.dispatch("text-proposal", "aaa", old="missing", new="b")[0], 1)

    def test_python_never_runs(self):
        self.assertEqual(self.dispatch("python-parse", "raise SystemExit(123)")[0], 0)
        code, body = self.dispatch("python-parse", "def spam(:")
        self.assertEqual(code, 1)
        self.assertIsNone(body["proposal"])
        self.assertIn("line 1", body["detail"])

    def test_refusals(self):
        packets = [b'{"schema":1,"schema":1}', b" " * (app.MAX_BYTES + 1),
                   b'{"schema":1,"kind":"python-parse","inputs":{"../a.py":"pass"},"options":{"file":"../a.py"}}']
        for raw in packets:
            code, wire = app.dispatch(raw)
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(wire)["status"], "refused")

    def test_output_budget(self):
        text = "x" + "a" * 127500
        code, body = self.dispatch("text-proposal", text, old="x", new="z" * 4096)
        self.assertEqual(code, 2)
        self.assertIsNone(body["proposal"])

    def test_real_stdin(self):
        packet = {"schema": 1, "kind": "python-parse", "inputs": {"a.py": "pass"},
                  "options": {"file": "a.py"}}
        result = subprocess.run([sys.executable, "-B", str(PATH)], input=json.dumps(packet).encode(),
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["status"], "passed")


if __name__ == "__main__":
    unittest.main()
