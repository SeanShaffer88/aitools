import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "testing"))
from ctxslice_diagnostics import parse_diagnostics


class DiagnosticsTests(unittest.TestCase):
    def test_rust_duplicates_and_fill_anchor(self):
        log = ("[2026-12-16T09:00:00Z] \x1b[31merror[E0308]\x1b[0m: mismatched  types\n"
               "Compiling fixture\nerror[E0308]: mismatched types\n --> src/main.rs:84:12\n"
               "error: could not compile a fixture\n"
               "error[E0308]: mismatched types\n --> src/other.rs:6:2\n")
        self.assertEqual(parse_diagnostics(log), [
            dict(code="E0308", count=3, message="mismatched types",
                 file="src/main.rs", line=84, column=12)])

    def test_native_paths(self):
        log = ("C:\\src\\test.cpp:12:4: error: missing name\n"
               "C:\\src\\build.cs(8,9): error CS0103: absent [C:\\src\\build.csproj]\n"
               "C:\\src\\other.cs(2): error CS0103: absent [C:\\src\\other.csproj]\n")
        first, second = parse_diagnostics(log)
        self.assertEqual((first["file"], first["line"], first["column"]), (r"C:\src\test.cpp", 12, 4))
        self.assertEqual((second["code"], second["count"], second["message"]), ("CS0103", 2, "absent"))

    def test_python_uses_last_frame(self):
        log = ('Traceback (most recent call last):\n  File "top.py", line 10, in main\n'
               '  File "src/runner.py", line 4, in work\n    raise ValueError("bad")\nValueError: bad\n')
        item, = parse_diagnostics(log)
        self.assertEqual((item["code"], item["file"], item["line"]), ("ValueError", "src/runner.py", 4))

    def test_test_summary_and_noise(self):
        log = "test foo ... ok\nFAILED tests/test_a.py::case - error\nFAILED tests/test_a.py::case - error\n"
        item, = parse_diagnostics(log)
        self.assertEqual((item["code"], item["count"], item["file"]), ("FAILED", 2, None))

    def test_does_not_attach_stale_locations(self):
        log = "error[E0308]: nope\nunrelated\n --> src/other.rs:6:2\n"
        self.assertIsNone(parse_diagnostics(log)[0]["file"])


if __name__ == "__main__":
    unittest.main()
