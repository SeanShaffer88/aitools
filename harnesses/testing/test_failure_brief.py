#!/usr/bin/env python3
"""Black-box tests for Failure Brief."""
import hashlib
import json
from pathlib import Path
import shutil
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



class SavedGateView(unittest.TestCase):
    def invoke(self, data, kind="softgate", gate_exit=1, expected_sha=None, extra=()):
        with tempfile.TemporaryDirectory() as scratch:
            report = Path(scratch) / "private-fixture.json"
            raw = data if isinstance(data, bytes) else json.dumps(data).encode()
            report.write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            result = subprocess.run(
                [sys.executable, "-I", "-B", str(CLI), "--report", str(report),
                 "--report-kind", kind, "--report-sha256", expected_sha or digest,
                 "--gate-exit", str(gate_exit), "--revision", SHA, "--format", "json",
                 *extra], capture_output=True, timeout=10)
            self.assertEqual(report.read_bytes(), raw)
            self.assertNotIn(b"private-fixture.json", result.stdout + result.stderr)
            return result

    def report(self, n=1, **row_override):
        row = dict(code="DEMO", path="src/demo.py", symbol=None, message=SECRET)
        row.update(row_override)
        return dict(ok=n == 0, counts=dict(files=1, findings=n), findings=[row] * n)

    def view(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLessEqual(len(result.stdout), 8192)
        self.assertNotIn(SECRET.encode(), result.stdout)
        view = json.loads(result.stdout)
        self.assertEqual(view["shown"] + view["omitted"], view["findings_total"])
        self.assertEqual(view["shown"], len(view["findings"]))
        return view

    def test_large_report_deterministic_and_unchanged(self):
        report = self.report(10000)
        report["findings"][-1] = dict(code="LAST", path="last.py", symbol=None, message="last")
        first = self.invoke(report)
        view = self.view(first)
        self.assertEqual(first.stdout, self.invoke(report).stdout)
        self.assertEqual(view["findings_total"], 10000)
        self.assertEqual((view["shown"], view["omitted"]), (20, 9980))
        self.assertEqual([x["index"] for x in view["findings"]], list(range(20)))
        self.assertEqual(view["reported_gate_exit"], 1)
        self.assertTrue(view["reported_evaluation_complete"])
        self.assertEqual(view["reported_counts"], {"findings": 10000})
        self.assertEqual(view["reported_counts_omitted"], 1)
        self.assertEqual(view["report_sha256"], hashlib.sha256(json.dumps(report).encode()).hexdigest())
        self.assertNotIn(b"LAST", first.stdout)
        print("Saved report view: %s bytes to %s bytes" % (len(json.dumps(report).encode()), len(first.stdout)))

    def test_redaction_and_error_exit(self):
        report = self.report(path="C:/Users/private-person/file.txt", symbol="private-label")
        view = self.view(self.invoke(report, gate_exit=2))
        self.assertEqual(view["reported_gate_exit"], 2)
        self.assertFalse(view["reported_evaluation_complete"])
        self.assertEqual(view["findings"], [dict(index=0, code="DEMO", path=None, line=None, location_omitted=True)])
        self.assertIsNone(self.view(self.invoke(self.report(path="private/file.txt")))["findings"][0]["path"])

    def test_reject_incomplete_or_malformed_including_omitted(self):
        malformed = self.report(21)
        malformed["findings"][-1] = {"code": "DEMO"}
        cases = [
            (malformed, 1), (dict(ok=True, counts={"findings": 0}, findings=[]), 0),
            (self.report(0), 1), (self.report(1), 0),
            (dict(ok=False, counts={"findings": 2}, findings=self.report()["findings"]), 1),
            ({**self.report(), "help": "not a gate"}, 1), (b"\xff", 1),
            (b'{"ok":false,"ok":true}', 1), (b'{"counts":{"x":NaN}}', 1),
            (b'{"counts":{"x":' + b'1' * 5000 + b'}}', 1),
            (b"x" * (16 * 1024 * 1024 + 1), 1),
        ]
        for data, gate_exit in cases:
            with self.subTest(kind=type(data), gate_exit=gate_exit):
                result = self.invoke(data, gate_exit=gate_exit)
                self.assertEqual((result.returncode, result.stdout), (1, b""))
        self.assertEqual(self.invoke(self.report(), expected_sha="f" * 64).returncode, 1)
        self.assertEqual(self.invoke(self.report(), extra=("--log", "not-used.log")).returncode, 2)

    def test_actual_gate_example_commands(self):
        examples = [
            ("gamegate", "tools/godot/gamegate.py", "check-scenes --root fixtures/godot/gamegate/project"),
            ("gamegate", "tools/godot/gamegate.py", "sim-combat --root fixtures/godot/gamegate --fixture combat.json"),
            ("gamegate", "tools/godot/gamegate.py", "verify-build --root fixtures/godot/gamegate --manifest manifest.json"),
            ("softgate", "tools/testing/softgate.py", "check-surface --root fixtures/testing/softgate --policy surface-policy.json"),
            ("softgate", "tools/testing/softgate.py", "check-hygiene --root fixtures/testing/softgate --policy hygiene-policy.json"),
            ("softgate", "tools/testing/softgate.py", "check-artifacts --root fixtures/testing/softgate --policy artifact-policy.json"),
            ("softgate", "tools/testing/softgate.py", "check-layout --root fixtures/testing/softgate --policy layout-policy.json"),
            ("opsforge", "tools/testing/opsforge.py", "impact --root fixtures/testing/opsforge --diff changes.diff --policy impact-policy.json"),
            ("opsforge", "tools/testing/opsforge.py", "diff-audit --root fixtures/testing/opsforge --diff changes.diff --policy audit-policy.json"),
            ("opsforge", "tools/testing/opsforge.py", "minimize --root fixtures/testing/opsforge --fixture trace.json"),
            ("opsforge", "tools/testing/opsforge.py", "ledger query --root fixtures/testing/opsforge --ledger ledger.json")
        ]
        for kind, script, flags in examples:
            with self.subTest(kind=kind, flags=flags):
                gate = subprocess.run([sys.executable, "-I", "-B", script, *flags.split(), "--json"],
                                      cwd=ROOT, capture_output=True, timeout=20)
                self.assertIn(gate.returncode, (0, 1), gate.stderr)
                view = self.view(self.invoke(gate.stdout, kind, gate.returncode))
                self.assertEqual(view["findings_total"], len(json.loads(gate.stdout)["findings"]))
                self.assertEqual(view["reported_gate_exit"], gate.returncode)

    def test_actual_gate_failures_and_invocation_errors(self):
        # Modify isolated copies of the repository's inert fixtures. Real
        # failure output, including line/symbol metadata, must be accepted
        # without suppressing an original nonzero exit or exposing messages.
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            soft = root / "soft"; ops = root / "ops"; game = root / "game"
            shutil.copytree(ROOT / "fixtures/testing/softgate", soft)
            shutil.copytree(ROOT / "fixtures/testing/opsforge", ops)
            shutil.copytree(ROOT / "fixtures/godot/gamegate", game)
            with (soft / "src/demo.py").open("a", encoding="utf-8") as stream:
                stream.write("\n# FORBIDDEN_MARKER\n")
            policy = json.loads((ops / "audit-policy.json").read_text(encoding="utf-8"))
            policy["allowed_paths"] = ["blocked/"]
            (ops / "audit-policy.json").write_text(json.dumps(policy), encoding="utf-8")
            (game / "sample.txt").write_bytes(b"changed synthetic input")
            examples = [
                ("softgate", "tools/testing/softgate.py", "check-hygiene", soft, "--policy", "hygiene-policy.json"),
                ("opsforge", "tools/testing/opsforge.py", "diff-audit", ops, "--diff", "changes.diff", "--policy", "audit-policy.json"),
                ("gamegate", "tools/godot/gamegate.py", "verify-build", game, "--manifest", "manifest.json"),
            ]
            for kind, script, command, fixture, *flags in examples:
                for actual_exit, target in ((1, fixture), (2, root / "absent")):
                    with self.subTest(kind=kind, actual_exit=actual_exit):
                        gate = subprocess.run([sys.executable, "-I", "-B", script,
                                               command, "--root", str(target), *flags, "--json"],
                                              cwd=ROOT, capture_output=True, timeout=20)
                        self.assertEqual(gate.returncode, actual_exit, gate.stderr)
                        view = self.view(self.invoke(gate.stdout, kind, gate.returncode))
                        raw = json.loads(gate.stdout)
                        self.assertGreater(len(raw["findings"]), 0)
                        self.assertEqual(view["findings_total"], len(raw["findings"]))
                        self.assertEqual(view["reported_gate_exit"], actual_exit)
                        self.assertEqual(view["reported_evaluation_complete"], actual_exit == 1)
                        for pointer in view["findings"]:
                            item = raw["findings"][pointer["index"]]
                            self.assertEqual(pointer["code"], item["code"])
                            self.assertEqual(pointer["line"], item.get("line"))
                            self.assertNotIn(item["message"].encode(), json.dumps(pointer).encode())

    def test_other_report_shapes(self):
        game = dict(status="error", counts={"findings":1}, findings=[
            dict(code="INVOCATION", file=".", line=None, node=None, message="invalid fixture")])
        self.assertEqual(self.view(self.invoke(game, "gamegate", 2))["reported_gate_exit"], 2)
        self.assertEqual(self.invoke(game, "gamegate", 1).returncode, 1)
        ops = dict(ok=False, counts={"findings":1}, findings=[
            dict(code="DEMO", path="src/demo.py", line=7, rule="private_rule", message=SECRET)])
        self.assertEqual(self.view(self.invoke(ops, "opsforge", 1))["findings"][0]["line"], 7)
        self.assertNotIn(b"private_rule", self.invoke(ops, "opsforge", 1).stdout)
        self.assertEqual(self.view(self.invoke(self.report(0), gate_exit=0))["findings_total"], 0)


if __name__ == "__main__":
    unittest.main()
