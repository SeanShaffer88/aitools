"""Black-box checks for pinned invocations and the local prompt audit."""
import hashlib
import json
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[2] / "tools/testing"
CONTROL = TOOLS / "toolbox_run_control.py"
VERSION = runpy.run_path(str(CONTROL))["VERSION"]


def pin(p):
    return {"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}


class ControlTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.audit = self.root / "audit"
        self.audit.mkdir()
        self.policy = self.root / "policy.json"
        self.lock = self.root / "lock.json"
        self.helper = self.root / "dev_helper.py"
        self.helper.write_text(
            "def main(argv):\n"
            "    api(1, '/api/chat', {'model':'fixture','messages':["
            "{'role':'system','content':'fixture system'},"
            "{'role':'user','content':'fixture prompt'}]})\n"
            "    print('mock draft')\n"
            "    return 0\n"
            "def api(port, route, body=None, timeout=240):\n"
            "    return {'fixture': True}\n", encoding="utf-8")
        self.fixture = self.root / "input.py"
        self.fixture.write_text("value = 1\n", encoding="utf-8")
        self.script = self.root / "example.py"
        self.script.write_text("print('pinned')\n", encoding="utf-8")
        self.policy.write_text(json.dumps({"schema": 1, "root": str(self.root), "read": ["input.py"]}))
        self.write_lock()

    def write_lock(self):
        self.lock.write_text(json.dumps({
            "schema": 1, "version": VERSION, "python": pin(Path(sys.executable).resolve()),
            "tools": {
                "example": {"kind": "python", "entry": pin(self.script), "requires": [],
                            "uses_prompt_audit": False},
                "local-draft": {"kind": "python", "entry": pin(TOOLS / "toolbox-model-draft.py"),
                                "requires": [pin(CONTROL)], "uses_prompt_audit": True},
            }, "child_pins": [pin(self.helper)]}), encoding="utf-8")

    def call(self, name, *args):
        return subprocess.run([sys.executable, "-B", str(CONTROL), "invoke", "--lock", str(self.lock),
                               "--audit-root", str(self.audit), name, "--", *map(str, args)],
                              capture_output=True, text=True, timeout=15)

    def records(self, name):
        return [json.loads(p.read_text(encoding="utf-8")) for p in self.audit.glob("run-*/" + name)]

    def test_commands_are_private_and_do_not_run(self):
        proc = subprocess.run([sys.executable, "-B", str(CONTROL), "commands",
                               "--lock", str(self.lock)], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["pinned"], ["example", "local-draft"])
        self.assertIn("status", result["base"])
        self.assertFalse(result["verified_readiness"])
        self.assertNotIn(str(self.root), proc.stdout)
        self.assertEqual(list(self.audit.iterdir()), [])

    def test_commands_refuse_an_invalid_registered_name(self):
        cfg = json.loads(self.lock.read_text(encoding="utf-8"))
        cfg["tools"]["../bad"] = cfg["tools"]["example"]
        self.lock.write_text(json.dumps(cfg), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", str(CONTROL), "commands",
                               "--lock", str(self.lock)], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("invalid registered", proc.stderr)
        self.assertFalse(proc.stdout)
    def test_pin_and_private_audit(self):
        result = self.call("example", "not-for-audit-plaintext")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "pinned")
        first = self.records("start.json")[0]
        self.assertEqual(first["tool"], "example")
        self.assertNotIn("not-for-audit-plaintext", json.dumps(first))
        self.assertEqual(self.records("finish.json")[0]["exit_code"], 0)

    def test_altered_script_does_not_run(self):
        self.script.write_text("raise RuntimeError('should not execute')\n", encoding="utf-8")
        result = self.call("example")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("does not match", result.stderr)
        self.assertEqual(self.records("finish.json")[0]["status"], "refused")

    def draft(self, name="input.py", extra=()):
        return self.call("local-draft", "--runner", self.helper, "--workspace", self.root,
                         "--policy", self.policy, "--file", name, "--task", "verify fixture", *extra)

    def test_local_prompt_is_audited_before_mock_send(self):
        before = self.fixture.read_bytes()
        result = self.draft()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "mock draft")
        prompt = self.records("prompt.json")[0]
        self.assertEqual(prompt["destination"], "local-loopback")
        self.assertEqual(prompt["request"]["messages"][1]["content"], "fixture prompt")
        self.assertEqual(self.fixture.read_bytes(), before)

    def test_allow_list_and_dry_run(self):
        (self.root / "other.py").write_text("secret = 1")
        bad = self.draft("other.py")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("allow-list", bad.stderr)
        dry = self.draft(extra=("--dry-run",))
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertFalse(json.loads(dry.stdout)["model_called"])
        self.assertFalse(self.records("prompt.json"))


if __name__ == "__main__":
    unittest.main()
