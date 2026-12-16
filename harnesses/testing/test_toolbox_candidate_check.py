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

    def approve(self, *options):
        rc, result = self.call(*options)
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


    def setup_behavior(self, value=42):
        self.file.write_bytes(b"import sys\nsys.stdout.buffer.write(b'41\\n')\n")
        self.patch.write_bytes((
            "--- a/sample.py\n+++ b/sample.py\n@@ -2 +2 @@\n"
            "-sys.stdout.buffer.write(b'41\\n')\n"
            f"+sys.stdout.buffer.write(b'{value}\\n')\n").encode())
        self.expected = self.root / "expected.json"
        self.expected.write_text(json.dumps("42\n"), encoding="utf-8")
        return ("--expect-stdout", str(self.expected))

    def run_probe(self, modes):
        job = json.loads((self.job / "job.json").read_bytes())
        steps = {step["name"]: step for step in job["steps"]}
        for name, rc in modes:
            step = steps[name]
            p = subprocess.run([sys.executable, *step["arguments"]],
                               cwd=self.job / "src", capture_output=True, timeout=12)
            self.assertEqual(p.returncode, rc, p.stderr.decode("utf-8", "replace"))
            yield json.loads(p.stdout)

    def test_behavior_stages_hashes_and_checks_original_and_candidate(self):
        flags = self.setup_behavior()
        original = self.file.read_bytes()
        approval = self.approve(*flags)
        self.assertFalse(self.job.exists())
        rc, report = self.call(*flags, *approval)
        self.assertEqual((rc, report["code_executed"], report["runs_reviewed_code_in_guest"]),
                         (0, False, True))
        for key, name in (("original", "baseline.py"), ("proposed", "candidate.py"),
                          ("probe", "probe.py"), ("expected_stdout", "expected.bin")):
            self.assertEqual(report[key + "_sha256"],
                             hashlib.sha256((self.job / "src" / name).read_bytes()).hexdigest())
        results = list(self.run_probe([("baseline-differs", 0), ("candidate-matches", 0)]))
        self.assertEqual([r["matched_expected"] for r in results], [False, True])
        self.assertEqual(self.file.read_bytes(), original)

    def test_valid_syntax_does_not_make_wrong_output_pass(self):
        flags = self.setup_behavior(43)
        self.assertEqual(self.call(*flags, *self.approve(*flags))[0], 0)
        [result] = self.run_probe([("candidate-matches", 1)])
        self.assertEqual(result["status"], "mismatch")
        self.assertNotIn("stdout", result)

    def test_stale_expected_output_and_already_correct_baseline(self):
        flags = self.setup_behavior()
        approval = self.approve(*flags)
        self.expected.write_text(json.dumps("41\n"), encoding="utf-8")
        self.assertEqual(self.call(*flags, *approval)[0], 1)
        self.assertFalse(self.job.exists())
        self.assertEqual(self.call(*flags, *self.approve(*flags))[0], 0)
        [result] = self.run_probe([("baseline-differs", 1)])
        self.assertTrue(result["matched_expected"])

    def test_malformed_expected_or_tampered_candidate_fails(self):
        flags = self.setup_behavior()
        for invalid in ("{}", '""', '"' + "x" * 4097 + '"'):
            self.expected.write_text(invalid, encoding="utf-8")
            self.assertEqual(self.call(*flags)[0], 1)
        self.assertFalse(self.job.exists())
        self.expected.write_text(json.dumps("42\n"), encoding="utf-8")
        self.assertEqual(self.call(*flags, *self.approve(*flags))[0], 0)
        (self.job / "src/candidate.py").write_text("raise SystemExit(23)\n", encoding="utf-8")
        [result] = self.run_probe([("candidate-matches", 2)])
        self.assertEqual(result["status"], "input_mismatch")


    def test_stderr_and_oversize_do_not_count_as_a_match(self):
        opts = self.setup_behavior()
        good = self.patch.read_bytes()
        for label, replacement in (
                ("stderr", b"sys.stderr.write('warning'); sys.stdout.buffer.write(b'42\\n')"),
                ("large", b"sys.stdout.buffer.write(b'x' * 4097)")):
            with self.subTest(label=label):
                self.job = self.root / label
                self.patch.write_bytes(good.replace(b"+sys.stdout.buffer.write(b'42\\n')",
                                                    b"+" + replacement))
                self.assertEqual(self.call(*opts, *self.approve(*opts))[0], 0)
                [result] = self.run_probe([("candidate-matches", 2)])
                self.assertEqual(result, {"status": "invalid_program_result", "exit_code": 0})


if __name__ == "__main__":
    unittest.main()
