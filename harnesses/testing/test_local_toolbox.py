"""Test the Toolbox with synthetic local paths and no real child programs."""

import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[2] / "tools/testing/local-toolbox.py"
SPEC = importlib.util.spec_from_file_location("local_toolbox", SOURCE)
APP = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(SOURCE.parent))
try:
    SPEC.loader.exec_module(APP)
finally:
    sys.path.pop(0)


class ToolboxTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="toolbox synthetic ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.program = self.root / "fake runner.exe"
        self.program.touch()
        self.catalog = self.root / "catalog.json"
        self.write_catalog({"gaterunner": str(self.program)})
        self.gate = self.root / "test gate.toml"
        self.gate.write_bytes(b"name = 'synthetic'\n")
        self.digest = hashlib.sha256(self.gate.read_bytes()).hexdigest()

    def write_catalog(self, tools):
        self.catalog.write_text(json.dumps({"schema": 1, "tools": tools}), encoding="utf-8")

    def execute(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = APP.main(["--config", str(self.catalog), *map(str, args)])
        return status, out.getvalue(), err.getvalue()

    def test_memory_page_counts_are_independent(self):
        record = APP.PerformanceInformation()
        record.page_size = 4096
        record.physical_total = 256
        record.physical_available = 64
        record.commit_limit = 1024
        record.commit_total = 512
        result = APP.memory_values(record)
        self.assertEqual(result["ram_available_bytes"], 262144)
        self.assertEqual(result["commit_headroom_bytes"], 2097152)
        record.commit_total = 1025
        self.assertEqual(APP.memory_values(record)["commit_headroom_bytes"], 0)
        record.physical_available = 257
        self.assertIsNone(APP.memory_values(record))

    def test_memory_advice_does_not_launch_programs(self):
        readings = {"ram_available_bytes": 2048 * APP.MIB,
                    "ram_total_bytes": 8192 * APP.MIB,
                    "commit_used_bytes": 8192 * APP.MIB,
                    "commit_limit_bytes": 16384 * APP.MIB,
                    "commit_headroom_bytes": 8192 * APP.MIB}
        with patch.object(APP, "read_windows_memory", return_value=readings), patch.object(APP, "call") as child:
            code, out, _ = self.execute("headroom", "memory", "--min-ram-mib", 4096, "--min-commit-mib", 8192)
            self.assertEqual(code, 1)
            result = json.loads(out)
            self.assertFalse(result["checks"]["ram"]["meets_floor"])
            self.assertTrue(result["checks"]["commit"]["meets_floor"])
            self.assertEqual(result["vram"]["status"], "unknown")
            code, out, _ = self.execute("headroom", "memory", "--min-ram-mib", 2048, "--text")
            self.assertEqual(code, 0)
            self.assertIn("2,048 MiB", out)
            self.assertIn("No memory is reserved", out)
            child.assert_not_called()

    def test_memory_missing_metrics_are_not_a_pass(self):
        with patch.object(APP, "read_windows_memory", return_value=None), patch.object(APP, "call") as child:
            code, out, _ = self.execute("headroom", "memory", "--min-commit-mib", 1)
            self.assertEqual(code, 1)
            self.assertIsNone(json.loads(out)["checks"]["commit"]["meets_floor"])
            child.assert_not_called()

    def test_existing_headroom_route_is_unchanged(self):
        self.write_catalog({"dev-headroom": str(self.program)})
        with patch.object(APP, "call", return_value=0) as child:
            self.assertEqual(self.execute("headroom", "build")[0], 0)
            child.assert_called_once_with([self.program, "preflight", "build", "--json"])

    def test_bad_memory_flags_do_not_sample_or_launch(self):
        with patch.object(APP, "read_windows_memory") as sample, patch.object(APP, "call") as child:
            for args in [("memory", "--min-ram-mib", "0"), ("build", "--text")]:
                with self.assertRaises(SystemExit) as error:
                    self.execute("headroom", *args)
                self.assertEqual(error.exception.code, 2)
            sample.assert_not_called()
            child.assert_not_called()

    def test_inventory_does_not_launch_programs(self):
        self.write_catalog({"gaterunner": str(self.program), "other": str(self.root / "missing")})
        with patch.object(APP, "call") as child:
            status, out, _ = self.execute("status")
        self.assertEqual(status, 1)
        self.assertEqual([row["present"] for row in json.loads(out)["tools"]], [True, False])
        child.assert_not_called()

    def test_relative_program_is_rejected(self):
        self.write_catalog({"gaterunner": "../some.exe"})
        status, _, err = self.execute("status")
        self.assertEqual(status, 2)
        self.assertIn("absolute path required", err)

    def test_gate_preview_and_spaces(self):
        with patch.object(APP, "call", return_value=0) as child:
            status, _, err = self.execute("gate", self.gate)
        self.assertEqual(status, 0)
        self.assertIn(self.digest, err)
        child.assert_called_once_with([self.program, "run", self.gate.resolve(), "--json", "--dry-run"],
                                      cwd=self.root.resolve())

    def test_changed_gate_is_not_executed(self):
        self.gate.write_bytes(b"name = 'altered'\n")
        with patch.object(APP, "call") as child:
            status, _, err = self.execute("gate", self.gate, "--approve-sha256", self.digest)
        self.assertEqual(status, 2)
        self.assertIn("nothing ran", err)
        child.assert_not_called()

    def test_reviewed_gate_propagates_child_failure(self):
        with patch.object(APP, "call", return_value=1) as child:
            status, _, _ = self.execute("gate", self.gate, "--approve-sha256", self.digest)
        self.assertEqual(status, 1)
        child.assert_called_once_with([self.program, "run", self.gate.resolve(), "--json"],
                                      cwd=self.root.resolve())

    def test_shell_wrapper_is_not_executed(self):
        wrapper = self.root / "not-a-program.cmd"
        wrapper.touch()
        self.write_catalog({"gaterunner": str(wrapper)})
        with patch.object(APP, "call") as child:
            status, _, err = self.execute("gate", self.gate)
        self.assertEqual(status, 2)
        self.assertIn("not a shell wrapper", err)
        child.assert_not_called()

    def test_handoff_default_is_plan(self):
        request = self.root / "request.json"
        request.touch()
        self.write_catalog({"local-helper-handoff": str(self.program)})
        with patch.object(APP, "call", return_value=0) as child:
            self.assertEqual(self.execute("handoff", request)[0], 0)
            self.assertEqual(self.execute("handoff", request, "--run")[0], 0)
        self.assertNotIn("--run", child.call_args_list[0].args[0])
        self.assertEqual(child.call_args_list[1].args[0][-1], "--run")


    def test_publish_check_uses_fixed_offline_flags(self):
        self.write_catalog({"publishpilot": str(self.program)})
        selected = self.root / "-draft file.txt"
        selected.touch()
        with patch.object(APP, "call", return_value=0) as child:
            self.assertEqual(self.execute("publish-check", "--root", self.root, "--", selected.name)[0], 0)
        child.assert_called_once_with([APP.sys.executable, "-E", "-B", self.program, "check", "--root",
                                       self.root.resolve(), "--json", "--", selected.name],
                                      cwd=self.root.resolve())

    def test_publish_check_refuses_files_outside_root(self):
        self.write_catalog({"publishpilot": str(self.program)})
        folder = self.root / "release"
        folder.mkdir()
        with patch.object(APP, "call") as child:
            self.assertEqual(self.execute("publish-check", "--root", folder, self.program)[0], 2)
        child.assert_not_called()

    def test_portable_check_only_calls_known_module_validation(self):
        package = self.root / "portableprofiles"
        package.mkdir()
        entry = package / "__main__.py"
        entry.touch()
        profile = self.root / "example.json"
        profile.touch()
        self.write_catalog({"portableprofiles": str(entry)})
        with patch.object(APP, "call", return_value=1) as child:
            self.assertEqual(self.execute("portable-check", profile, "--strict")[0], 1)
        child.assert_called_once_with([APP.sys.executable, "-E", "-B", "-m", "portableprofiles", "check",
                                       profile.resolve(), "--root", self.root.resolve(),
                                       "--format", "json", "--strict"], cwd=self.root)


if __name__ == "__main__":
    unittest.main()
