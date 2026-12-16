"""Exercise the wrapper with a synthetic module, not a private checkout."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ENTRY = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-portable-proof.py"


class PortableProofWrapperTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.sample = self.root / "sample"
        self.sample.mkdir()
        self.sample_file = self.sample / "app.txt"
        self.sample_file.write_text("synthetic", encoding="utf-8")
        self.package_root = self.root / "controls"
        self.package_root.mkdir()
        self.package = self.package_root / "portableproof"
        self.package.mkdir()
        for name in ("__init__.py", "cli.py", "core.py"):
            (self.package / name).touch()
        (self.package / "__main__.py").write_text(
            "import json, sys\n"
            "assert '--format' in sys.argv and 'json' in sys.argv\n"
            "print(json.dumps({'test_action':sys.argv[1]}))\n"
            "sys.exit(3 if sys.argv[1] == 'diff' else 0)\n", encoding="utf-8")
        self.report = self.root / "report.json"

    def run_tool(self, *flags, code=0):
        run = subprocess.run([sys.executable, "-B", str(ENTRY), "--package-root",
                              str(self.package_root), *map(str, flags)],
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode, code, (run.stdout, run.stderr))
        return json.loads(run.stdout)

    def test_new_report_does_not_modify_sample(self):
        report = self.run_tool("snapshot", "--root", self.sample, "--report", self.report)
        self.assertFalse(report["app_started"])
        self.assertFalse(report["sample_files_written"])
        self.assertEqual(self.sample_file.read_text(), "synthetic")
        self.assertEqual(json.loads(self.report.read_text())["test_action"], "snapshot")

    def test_refuse_report_inside_sample_and_existing_report(self):
        sub = self.sample / "out.json"
        self.assertIn("outside", self.run_tool("snapshot", "--root", self.sample, "--report", sub,
                                               code=2)["reason"])
        self.assertFalse(sub.exists())
        self.report.write_text("do not overwrite", encoding="ascii")
        self.run_tool("snapshot", "--root", self.sample, "--report", self.report, code=2)
        self.assertEqual(self.report.read_text(), "do not overwrite")

    def test_linux_symlinks_or_windows_links_are_refused_when_available(self):
        try:
            (self.sample / "linked").symlink_to(self.package_root, target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation is not permitted")
        x = self.run_tool("snapshot", "--root", self.sample, "--report", self.report, code=2)
        self.assertIn("link", x["reason"])
        self.assertFalse(self.report.exists())

    def test_device_and_stream_report_names_are_refused(self):
        for name in ("NUL.json", "existing:stream.json"):
            with self.subTest(name=name):
                outcome = self.run_tool("snapshot", "--root", self.sample,
                                        "--report", self.root / name, code=2)
                self.assertIn("normal file name", outcome["reason"])


    def test_differences_keep_native_exit_code(self):
        self.report.write_text("{}", encoding="ascii")
        self.assertEqual(self.run_tool("diff", self.report, self.report, code=3)["test_action"], "diff")


if __name__ == "__main__":
    unittest.main()
