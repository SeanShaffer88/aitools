import contextlib
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = spec_from_file_location("toolbox_repro", Path(__file__).resolve().parents[2]
                               / "tools" / "testing" / "toolbox-repro.py")
app = module_from_spec(spec)
spec.loader.exec_module(app)


class ReproTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_case(self, relative, *options):
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            status = app.main(["--root", str(self.root), "--file", relative, *options])
        return status, json.loads(capture.getvalue())

    def test_verified_smaller_repro_and_no_write(self):
        source = 'x = 1\nprint("not run")\ny =\nx = 2\n'
        path = self.root / "invalid.py"
        path.write_bytes(source.encode("utf-8"))
        status, result = self.run_case(path.name)
        self.assertEqual(status, 0)
        self.assertEqual(result["fixture"], "y =\n")
        self.assertEqual(app.failure(result["fixture"]), app.failure(source))
        self.assertEqual(path.read_text(encoding="utf-8"), source)

    def test_runnable_source_is_not_executed_or_echoed(self):
        (self.root / "runtime.py").write_text("raise RuntimeError('no run')", encoding="utf-8")
        status, result = self.run_case("runtime.py")
        self.assertEqual(status, 1)
        self.assertIsNone(result["fixture"])

    def test_invalid_boundaries(self):
        (self.root / "huge.py").write_bytes(b"x" * (app.MAX_BYTES + 1))
        for filename in ("huge.py", "../outside.py", "missing.py", "unsupported.rs", ".secret.py"):
            with self.subTest(filename=filename):
                self.assertEqual(self.run_case(filename)[0], 2)

    def test_iteration_ceiling(self):
        source = "".join("x = 1\n" for _ in range(12)) + "y =\n"
        (self.root / "limited.py").write_text(source, encoding="utf-8")
        status, result = self.run_case("limited.py", "--max-attempts", "1")
        self.assertEqual(status, 0)
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(app.failure(result["fixture"]), app.failure(source))


if __name__ == "__main__":
    unittest.main()
