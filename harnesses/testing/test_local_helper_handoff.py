#!/usr/bin/env python3
"""Test the local evidence handoff with synthetic reports."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools/testing/local-helper-handoff.py"
FIXTURES = ROOT / "fixtures/testing/local-helper-handoff"


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for file in FIXTURES.iterdir():
            shutil.copyfile(file, self.root / file.name)

    def call(self, request, *flags):
        result = subprocess.run([sys.executable, str(TOOL), str(self.root / request), *flags],
                                capture_output=True, timeout=25, check=False)
        return result.returncode, json.loads(result.stdout)

    def replace(self, name, update):
        path = self.root / name
        value = json.loads(path.read_text(encoding="utf-8"))
        update(value)
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_plan_does_not_consume_evidence(self):
        report = self.root / "report.xml"
        report.write_text("not XML", encoding="utf-8")
        code, plan = self.call("junit.json")
        self.assertEqual((code, plan["status"], plan["executed"]), (0, "planned", False))
        self.assertEqual(report.read_text(), "not XML")
        code, verdict = self.call("junit.json", "--run")
        self.assertEqual((code, verdict["status"], verdict["executed"]), (1, "check-did-not-pass", True))

    def test_junit_pass_and_required_case_failure(self):
        code, result = self.call("junit.json", "--run")
        self.assertEqual((code, result["recipe"], result["status"]), (0, "junit-evidence", "evidence-matched"))
        (self.root / "required.json").write_text('[["Synthetic","absent"]]', encoding="utf-8")
        code, result = self.call("junit.json", "--run")
        self.assertEqual((code, result["exit_code"]), (1, 1))

    def test_failure_brief_does_not_turn_failure_into_pass(self):
        code, receipt = self.call("gate-failure.json", "--run")
        self.assertEqual((code, receipt["status"], receipt["result"]["result"]), (0, "brief-ready", "FAIL"))

    def test_unknown_recipe_and_executable_rejected(self):
        self.replace("junit.json", lambda value: value.update(scope="unreviewed"))
        self.assertEqual(self.call("junit.json", "--run"), (2, {"version": 1, "status": "unknown", "executed": False}))
        self.replace("junit.json", lambda value: value.update(scope="junit", command="python"))
        self.assertEqual(self.call("junit.json", "--run")[0], 2)

    def test_paths_cannot_escape_request_with_traversal_and_streams(self):
        for value in ("../report.xml", "/report.xml", "C:/report.xml", "report.xml:stream", "NUL.txt"):
            with self.subTest(value=value):
                self.replace("junit.json", lambda data: data["inputs"].update(report=value))
                self.assertEqual(self.call("junit.json", "--run")[0], 2)

    def test_linked_input_rejected_when_available(self):
        try:
            (self.root / "link.xml").symlink_to(self.root / "report.xml")
        except OSError:
            self.skipTest("creating a symbolic link requires host support")
        self.replace("junit.json", lambda data: data["inputs"].update(report="link.xml"))
        self.assertEqual(self.call("junit.json", "--run")[0], 2)

    def test_duplicates_and_oversized_requests_rejected(self):
        (self.root / "duplicate.json").write_text('{"version":1,"version":1}', encoding="utf-8")
        (self.root / "large.json").write_text(" " * 8193, encoding="utf-8")
        for filename in ("duplicate.json", "large.json"):
            self.assertEqual(self.call(filename, "--run")[0], 2)


if __name__ == "__main__":
    unittest.main()
