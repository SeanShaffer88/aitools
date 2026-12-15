#!/usr/bin/env python3
"""Black-box tests for Failure Brief."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/testing/failure-brief.py"
SHA = "acbdef0123456789acbdef0123456789acbdef01"
SECRET = "example synthetic value 314159"


def run_data(*results):
    return {"version": 1, "dry_run": False,
            "steps": [dict(name=name, result=result, duration=0.1, required=required)
                      for name, result, required in results]}


def transcript(payload, status="FAIL", step="build", newline="\n", dash="-"):
    lines = ["Gate: fixture (1 step)", f"[step 1/1 {dash} 0% {dash} ETA unknown] {step}: fixture"]
    lines += [f"[{step}] {line}" for line in payload]
    lines += [f"Step '{step}' {status} (required) {dash} stopping gate.", "", "Summary:", ""]
    return newline.join(lines).encode("utf-8")


class FailureBrief(unittest.TestCase):
    def invoke(self, progress, data=None, extra=(), output="json"):
        with tempfile.TemporaryDirectory() as scratch:
            run = Path(scratch) / "run.json"
            log = Path(scratch) / "private-file-name.log"
            if data is None:
                data = run_data(("build", "FAIL", True))
            run.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
            original = run.read_bytes()
            log.write_bytes(progress)
            result = subprocess.run(
                [sys.executable, str(CLI), "--run", str(run), "--log", str(log),
                 "--revision", SHA, "--format", output, *extra],
                capture_output=True, timeout=10,
            )
            self.assertEqual(log.read_bytes(), progress)
            self.assertEqual(run.read_bytes(), original)
            self.assertNotIn(b"private-file-name.log", result.stdout + result.stderr)
            return result

    def ok(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_first_useful_error_and_size(self):
        payload = ["warning: let build finish"] * 90 + [
            "src/demo.rs:17:9: error: not a valid fixture",
            "error: last error should not appear",
        ]
        log = transcript(payload, newline="\r\n", dash="\u2014")
        result = self.invoke(log)
        brief = self.ok(result)
        self.assertEqual(brief["first_error"],
                         {"line": 93, "excerpt": "src/demo.rs:17:9: error: not a valid fixture"})
        self.assertEqual(brief["step"], "build")
        self.assertEqual(brief["revision"], SHA)
        self.assertIn("not inferred or bound", brief["revision_source"])
        self.assertLess(len(result.stdout), len(log))
        print(f"Synthetic example: {len(log)} raw bytes, {len(result.stdout)} brief bytes")

    def test_credentials_never_emitted(self):
        for label in (
            f'password="{SECRET}"', f'"api_key": "{SECRET}"',
            f"Authorization: Bearer {SECRET}", f"https://user:{SECRET}@example.invalid",
            f"client_secret={SECRET}", f"X-Auth-Token: {SECRET}", f"Cookie: {SECRET}",
            "ghp_" + "demo" * 9, "github_pat_" + "demo_" * 6, "".join(("-----BEGIN ", "PRIVATE KEY-----")),
            f"--token {SECRET}",
        ):
            with self.subTest(label=label):
                log = transcript([f"error: setup failed {label}"])
                result = self.invoke(log)
                self.assertEqual(self.ok(result)["first_error"]["excerpt"],
                                 "error: setup failed [REDACTED]")
                self.assertNotIn(label.encode(), result.stdout + result.stderr)
                self.assertNotIn(SECRET.encode(), result.stdout + result.stderr)

    def test_no_error_and_timeout_are_not_proof(self):
        result = self.invoke(transcript(["done maybe", "warning: unsigned"], status="TIMEOUT"),
                             run_data(("build", "TIMEOUT", True)))
        brief = self.ok(result)
        self.assertEqual(brief["result"], "TIMEOUT")
        self.assertIsNone(brief["first_error"])
        ascii_result = self.invoke(transcript(["warning: unsigned"]), output="text")
        self.assertIn(b"No recognized error", ascii_result.stdout)
        self.assertIn(b"Not a gate verdict", ascii_result.stdout)

    def test_malformed_results_and_logs_are_refused(self):
        proper = transcript(["error: failed"])
        for progress, data in [
            (b"bad\x00text", None), (b"\xff", None), (b"x" * (4 * 1024 * 1024 + 1), None),
            (transcript(["x" * 16385]), None), (proper + proper, None),
            (proper, b"{"), (proper, b'{"version":1,"version":1}'),
            (proper, b"x" * (256 * 1024 + 1)), (proper, {**run_data(("build", "FAIL", True)), "dry_run": True}),
            (transcript(["error: bad"], step="another"), None),
            (transcript(["error: bad"], status="TIMEOUT"), None),
            (proper.replace(b"error: failed", b"\x1b[31merror: failed"), None),
        ]:
            with self.subTest(size=len(progress), data=type(data)):
                result = self.invoke(progress, data)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")
                self.assertTrue(result.stderr.startswith(b"error:"))

    def test_multi_failure_requires_selection(self):
        log = b"""Gate: fixture (2 steps)
[step 1/2 - 0% - ETA unknown] prep: fixture
[prep] error: optional failure
Step 'prep' FAIL (optional) - continuing.
[step 2/2 - 50% - ETA based on completed steps] build: fixture
[build] error[E0001]: build failure
Step 'build' FAIL (required) - stopping gate.

Summary:
"""
        data = run_data(("prep", "FAIL", False), ("build", "FAIL", True))
        self.assertEqual(self.invoke(log, data).returncode, 1)
        selected = self.ok(self.invoke(log, data, ("--step", "build")))
        self.assertEqual(selected["first_error"]["line"], 6)
        self.assertNotIn("optional failure", selected["first_error"]["excerpt"])

    def test_revision_input_is_not_inferred_or_echoed_on_error(self):
        log = transcript(["error: " + "b" * 40])
        brief = self.ok(self.invoke(log))
        self.assertEqual(brief["revision"], SHA)
        bad = self.invoke(log, extra=("--revision", SECRET))
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(SECRET.encode(), bad.stderr + bad.stdout)


if __name__ == "__main__":
    unittest.main()
