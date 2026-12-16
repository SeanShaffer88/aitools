import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-candidate-check.py"
DIFF = "--- a/sample.py\n+++ b/sample.py\n@@ -1 +1 @@\n-value = 0\n+value = 1\n"


class Candidate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "project"
        self.project.mkdir()
        self.file = self.project / "sample.py"
        self.file.write_bytes(b"value = 0\r\n")
        self.patch = self.root / "patch.diff"
        self.patch.write_bytes(DIFF.encode())
        self.job = self.root / "job"

    def call(self, *options):
        p = subprocess.run([sys.executable, "-B", str(TOOL),
                            "--root", str(self.project), "--patch", str(self.patch),
                            "--file", "sample.py", "--job-folder", str(self.job),
                            *options], capture_output=True, timeout=10)
        return p.returncode, json.loads(p.stdout)

    def approve(self):
        rc, result = self.call()
        self.assertEqual((rc, result["status"]), (0, "planned"))
        return "--approve-sha256", result["approval_sha256"]

    def test_preview_stage_replay(self):
        approval = self.approve()
        self.assertFalse(self.job.exists())
        rc, result = self.call(*approval)
        self.assertEqual((rc, result["status"], result["code_executed"]), (0, "staged", False))
        self.assertEqual(self.file.read_bytes(), b"value = 0\r\n")
        self.assertEqual(self.patch.read_bytes(), DIFF.encode())
        candidate = self.job / "src/candidate.py"
        self.assertEqual(candidate.read_bytes(), b"value = 1\r\n")
        definition = self.job / "job.json"
        self.assertEqual(result["proposed_sha256"], hashlib.sha256(candidate.read_bytes()).hexdigest())
        self.assertEqual(result["job_sha256"], hashlib.sha256(definition.read_bytes()).hexdigest())
        self.assertEqual(json.loads(definition.read_bytes())["steps"][0]["arguments"],
                         ["-I", "-m", "py_compile", "candidate.py"])
        self.assertEqual(self.call(*approval)[0], 1)
        self.assertEqual(candidate.read_bytes(), b"value = 1\r\n")

    def test_stale_source_and_patch(self):
        approval = self.approve()
        self.file.write_bytes(b"value = 0\r\nother = 2\r\n")
        self.assertEqual(self.call(*approval)[0], 1)
        self.file.write_bytes(b"value = 0\r\n")
        self.patch.write_bytes(DIFF.replace("+value = 1", "+value = 2").encode())
        self.assertEqual(self.call(*approval)[0], 1)
        self.assertFalse(self.job.exists())

    def test_refuses_bad_path_shift_and_mixed_eol(self):
        self.assertEqual(self.call("--job-folder", str(self.project / "different"))[0], 1)
        self.file.write_bytes(b"# Comment\nvalue = 0\n")
        self.assertEqual(self.call()[0], 1)
        self.file.write_bytes(b"value = 0\nvalue = 0\n")
        self.assertEqual(self.call()[0], 1)
        self.file.write_bytes(b"value = 0\r\nother = 2\n")
        self.assertEqual(self.call()[0], 1)

    def test_multiple_exact_hunks_and_no_final_newline(self):
        self.file.write_bytes(b"value = 0\n# Keep\nlast = 5")
        self.patch.write_bytes((DIFF + "@@ -3 +3 @@\n-last = 5\n"
                                "\\ No newline at end of file\n+last = 6\n"
                                "\\ No newline at end of file\n").encode())
        self.assertEqual(self.call(*self.approve())[0], 0)
        self.assertEqual((self.job / "src/candidate.py").read_bytes(), b"value = 1\n# Keep\nlast = 6")

    def test_bad_syntax_fails_and_valid_code_is_not_executed(self):
        self.patch.write_bytes(DIFF.replace("+value = 1", "+if True print(5)").encode())
        self.assertEqual(self.call(*self.approve())[0], 0)
        candidate = self.job / "src/candidate.py"
        check = [sys.executable, "-I", "-m", "py_compile", str(candidate)]
        bad = subprocess.run(check, capture_output=True, timeout=10)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn(b"SyntaxError", bad.stderr)
        self.job = self.root / "valid-job"
        self.patch.write_bytes(DIFF.replace("+value = 1", "+raise RuntimeError('not run')").encode())
        self.assertEqual(self.call(*self.approve())[0], 0)
        check[-1] = str(self.job / "src/candidate.py")
        self.assertEqual(subprocess.run(check, capture_output=True, timeout=10).returncode, 0)
        self.assertEqual(self.file.read_bytes(), b"value = 0\r\n")


if __name__ == "__main__":
    unittest.main()
