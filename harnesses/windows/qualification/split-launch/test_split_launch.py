"""Build and exercise only two fixed inert children; no product executable."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SOURCES = ("SplitLaunchState.cs", "SplitLaunchPureTests.cs", "SplitLaunchDummy.cs",
           "SplitLaunchEarlyDummy.cs", "SplitLaunchNativeTest.cs")


class SplitLaunchTests(unittest.TestCase):
    def test_fixed_source_scope(self):
        driver = (HERE / SOURCES[-1]).read_text(encoding="utf-8")
        state = (HERE / SOURCES[0]).read_text(encoding="utf-8")
        self.assertEqual(driver.count("Process.Start("), 1)
        self.assertIn("IntPtr handle=child.Handle", driver)
        self.assertIn("FileMode.CreateNew", driver)
        self.assertIn("DummyBuildPins.NormalSha", driver)
        for name in SOURCES:
            source = (HERE / name).read_text(encoding="utf-8")
            for forbidden in ("OpenProcess(", "Process.GetProcessById", "Process.Kill",
                              "SetForegroundWindow", "SendInput", "File.Delete",
                              "WebClient", "HttpClient", "runas", "DllImport(\"advapi32"):
                self.assertNotIn(forbidden, source)
        for field in ("pid=", "ownerHwnd=", "startUtcTicks=", "session="):
            self.assertNotIn(field, state)

    @unittest.skipUnless(os.name == "nt", "Windows x64 Framework compiler/native APIs")
    def test_fixed_compiled_children(self):
        windir = Path(os.environ["SystemRoot"])
        csc = windir / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
        self.assertTrue(csc.is_file(), "Required Windows Framework64 compiler missing")
        with tempfile.TemporaryDirectory(prefix="aitools-split-launch-") as tmp:
            root = Path(tmp).resolve()

            def run(command, timeout):
                result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, timeout=timeout,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stderr, "")
                return result.stdout

            def build(name, *sources):
                output = root / name
                run([str(csc), "/nologo", "/warnaserror+", "/platform:x64",
                     "/target:exe", "/optimize+", "/out:" + str(output),
                     *map(str, sources)], 30)
                return output

            pure = build("SplitLaunchPureTests.exe", HERE / SOURCES[0], HERE / SOURCES[1])
            self.assertIn("52 passed", run([str(pure)], 10))
            normal = build("SplitLaunchDummy.exe", HERE / SOURCES[2])
            early = build("SplitLaunchEarlyDummy.exe", HERE / SOURCES[3])
            # Pin exact freshly built bytes, not compiler-version-specific binary hashes.
            def sha(path):
                return hashlib.sha256(path.read_bytes()).hexdigest().upper()

            pins = root / "DummyBuildPins.cs"
            pins.write_text(
                'internal static class DummyBuildPins {\n'
                'internal const string NormalSha="' + sha(normal) + '";\n'
                'internal const string EarlySha="' + sha(early) + '";\n}\n',
                encoding="ascii",
            )
            native = build("SplitLaunchNativeTest.exe", HERE / SOURCES[0],
                           HERE / SOURCES[4], pins)
            self.assertIn("19 passed", run([str(native)], 35))
            actual = (root / "native-dummy-receipt.txt").read_text(encoding="utf-8")
            self.assertEqual(actual, "SPLIT-LAUNCH-RECEIPT-V1\nattempts=1\n"
                             "processBound=true\nownerBound=true\nimageSha256=" +
                             sha(normal) + "\n")
            self.assertEqual((root / "receipt-collision-synthetic.txt").read_bytes(),
                             b"synthetic existing receipt\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)