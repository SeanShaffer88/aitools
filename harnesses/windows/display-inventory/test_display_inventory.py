"""Compile and run only pure synthetic controls in CI, never the display probe."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "DisplayInventory.cs"


class DisplayInventoryTests(unittest.TestCase):
    def test_source_scope(self):
        source = SOURCE.read_text(encoding="utf-8")
        for forbidden in (
            "ChangeDisplaySettings", "SetDisplayConfig", "SetWindowPos",
            "ShowWindow(", "SetForegroundWindow", "SendInput", "PostMessage",
            "Process.Start", "OpenProcess", "GetDC(", "BitBlt", "File.Write",
        ):
            self.assertNotIn(forbidden, source)
        self.assertEqual(source.count("var h=CreateWindowEx("), 1)
        self.assertIn("finally{Need(DestroyWindow(h)", source)
        self.assertIn("finally{Need(SetThreadDpiAwarenessContext(prior)", source)
        self.assertIn("AreDpiAwarenessContextsEqual(GetWindowDpiAwarenessContext(h),Pmv2)", source)
        self.assertIn("if(options.SelfTest)return SelfTest();", source)

    @unittest.skipUnless(sys.platform == "win32", "Windows compiler required")
    def test_pure_controls(self):
        csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        self.assertTrue(csc.is_file())
        with tempfile.TemporaryDirectory(prefix="display-inventory-tests-") as tmp:
            exe = Path(tmp) / "DisplayInventory.exe"
            def run(args, expected=0):
                result = subprocess.run(
                    [str(arg) for arg in args], cwd=tmp, stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=30,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                self.assertEqual(result.stderr, "")
                return result.stdout
            run([csc, "/nologo", "/warnaserror+", "/platform:x64",
                 "/out:" + str(exe), SOURCE])
            self.assertIn("29 synthetic checks passed; no Win32 calls.",
                          run([exe, "--self-test"]))
            self.assertIn("--stable-samples", run([exe, "--help"]))
            for args in (["--stable-samples"], ["--stable-samples", "21"],
                         ["--self-test", "--require-mixed"], ["--unknown"]):
                self.assertEqual(run([exe, *args], 2), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
