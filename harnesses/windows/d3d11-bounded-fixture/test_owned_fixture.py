"""Pure fixture protocol, admission, and failure-policy tests; no GPU calls."""
from __future__ import annotations

import ctypes
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("owned_fixture", ROOT / "owned_fixture.py")
assert SPEC and SPEC.loader
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class ProtocolTests(unittest.TestCase):
    def test_transient_ids_never_in_result(self):
        raw = b"READY 12345678 abcdef01\r\nDONE 248\r\n"
        result = module.protocol_summary(raw)
        self.assertEqual(result, {"hardware_ready": True, "completed_frames": 248, "protocol": "completed"})
        serialized = json.dumps(result)
        self.assertNotIn("12345678", serialized)
        self.assertNotIn("abcdef01", serialized)

    def test_malformed_or_excess_refused(self):
        samples = [
            b"READY 12345678 abcdef01\nDONE 0\n",
            b"READY 12345678 abcdef01\nDONE 361\n",
            b"READY 12345678 abcdef01\nDONE 1",
            b"READY 1 2\nDONE 1\n",
            b"READY 12345678 abcdef01\nDONE 2\nextra private text\n",
            b"UNAVAILABLE C:\\Users\\private\n",
            b"\xff\n",
            b"a" * 257,
        ]
        for raw in samples:
            with self.subTest(raw=raw[:30]):
                result = module.protocol_summary(raw)
                self.assertEqual(result["protocol"], "invalid")
                self.assertEqual(result["completed_frames"], 0)
                self.assertNotIn("private", json.dumps(result))

    def test_fixed_failure_categories(self):
        for phase in module.PHASES:
            result = module.protocol_summary(f"UNAVAILABLE {phase}\n".encode())
            self.assertEqual(result, {"hardware_ready": False, "completed_frames": 0, "protocol": phase})
        result = module.protocol_summary(b"READY 11111111 22222222\nUNAVAILABLE frame_completion\n")
        self.assertTrue(result["hardware_ready"])
        self.assertEqual(result["protocol"], "frame_completion")


class PolicyTests(unittest.TestCase):
    def test_only_owned_finished_passes(self):
        receipt = {"job_assignment_verified": True, "job_active_after_cleanup": 0,
                   "watchdog_timeout": False, "reason": "process_finished", "process_exit": 0,
                   "fixture_summary": {"hardware_ready": True, "completed_frames": 120, "protocol": "completed"}}
        self.assertEqual(module.outcome(receipt), "pass")
        for key, value in (("job_assignment_verified", False), ("job_active_after_cleanup", 1),
                           ("job_active_after_cleanup", None), ("watchdog_timeout", True),
                           ("reason", "outer_guard_failed"), ("process_exit", 1),
                           ("fixture_summary", None)):
            self.assertEqual(module.outcome(dict(receipt, **{key: value})), "inconclusive")
        for key, value in (("hardware_ready", False), ("completed_frames", 0),
                           ("completed_frames", 361), ("protocol", "invalid")):
            result = dict(receipt, fixture_summary=dict(receipt["fixture_summary"], **{key: value}))
            self.assertEqual(module.outcome(result), "inconclusive")
        unavailable = dict(receipt, process_exit=1, fixture_summary={
            "hardware_ready": False, "completed_frames": 0, "protocol": "hardware_device"})
        self.assertEqual(module.outcome(unavailable), "unavailable")
        self.assertEqual(module.outcome(dict(unavailable, job_active_after_cleanup=1)), "inconclusive")

    def test_ordinary_local_lexical_paths(self):
        self.assertTrue(module.ordinary_windows_path(r"C:\Synthetic\GpuD3D11Fixture.exe"))
        for raw in (r"\\server\share\GpuD3D11Fixture.exe", r"\\?\C:\GpuD3D11Fixture.exe",
                    r"\\.\C:\GpuD3D11Fixture.exe", r"C:relative.exe", r"C:\folder\..\test.exe",
                    r"C:\folder\NUL.exe", r"C:\folder\data.exe:stream", r"C:\folder\bad.\test.exe"):
            self.assertFalse(module.ordinary_windows_path(raw), raw)

    def test_volume_refusal_before_filesystem(self):
        class Kernel:
            def GetDriveTypeW(self, root):
                return 4 if root.startswith("Z:") else 3
            def QueryDosDeviceW(self, drive, buf, length):
                self.last_drive = drive
                buf.value = r"\??\C:\folder" if drive == "S:" else r"\Device\HarddiskVolume3"
                return len(buf.value)
        kernel = Kernel()
        self.assertFalse(module.local_volume(kernel, "Z:\\"))
        self.assertFalse(hasattr(kernel, "last_drive"))
        self.assertFalse(module.local_volume(kernel, "S:\\"))
        self.assertTrue(module.local_volume(kernel, "C:\\"))

    def test_x64_pe_minimum_architecture(self):
        data = bytearray(70)
        data[:2] = b"MZ"
        data[60:64] = (64).to_bytes(4, "little")
        data[64:] = b"PE\0\0\x64\x86"
        self.assertTrue(module.x64_pe_header(bytes(data)))
        data[69] = 1
        self.assertFalse(module.x64_pe_header(bytes(data)))
        self.assertFalse(module.x64_pe_header(b"MZ"))

    def test_source_fixed_workload_and_ownership_order(self):
        fixture = (ROOT / "GpuD3D11Fixture.cpp").read_text(encoding="utf-8")
        source = (ROOT / "owned_fixture.py").read_text(encoding="utf-8")
        for token in ("D3D_FEATURE_LEVEL_11_0", "D3D_DRIVER_TYPE_HARDWARE",
                      "DXGI_ADAPTER_FLAG_SOFTWARE", "ActiveTime = 12s",
                      "MaxFrames = 360", "FrameSpacing = 33334us", "ReserveEdge = 2048",
                      "MainWidth = 1024, MainHeight = 576", "80ms", "FILE_TYPE_PIPE"):
            self.assertIn(token, fixture)
        self.assertNotIn("D3D_DRIVER_TYPE_WARP", fixture)
        main = fixture[fixture.index("int main()"):]
        self.assertLess(main.index("FILE_TYPE_PIPE"), main.index("D3D11CreateDevice"))
        run = source[source.index("def run_owned"):source.index("def main")]
        self.assertLess(run.index("CREATE_SUSPENDED"), run.index("AssignProcessToJobObject"))
        self.assertLess(run.index("AssignProcessToJobObject"), run.index("ResumeThread"))
        self.assertIn("PROC_THREAD_ATTRIBUTE_HANDLE_LIST", run)
        self.assertIn("TerminateJobObject", run)
        self.assertIn("job_active_after_cleanup", run)
        self.assertNotIn("json.dump(output", run)


@unittest.skipUnless(os.name == "nt" and ctypes.sizeof(ctypes.c_void_p) == 8
                     and sys.getwindowsversion().build >= 22000,
                     "Windows local file admission plan only")
class NativePlanTests(unittest.TestCase):
    def test_windows_plan_never_starts_fake_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exe = root / "GpuD3D11Fixture.exe"
            receipt = root / "receipt.json"
            # Deliberately incomplete PE, never executed: proves plan is not launch.
            data = bytearray(70)
            data[:2] = b"MZ"
            data[60:64] = (64).to_bytes(4, "little")
            data[64:] = b"PE\0\0\x64\x86"
            exe.write_bytes(data)
            argv = ["--fixture", str(exe), "--sha256", hashlib.sha256(data).hexdigest(),
                    "--receipt", str(receipt)]
            with patch.object(module, "run_owned") as run, patch("builtins.print"):
                self.assertEqual(module.main(argv), 0)
                run.assert_not_called()
                self.assertFalse(receipt.exists())
                bad = list(argv); bad[3] = "0" * 64
                self.assertEqual(module.main(bad), 2)
                run.assert_not_called()
                self.assertFalse(receipt.exists())


if __name__ == "__main__":
    unittest.main()
