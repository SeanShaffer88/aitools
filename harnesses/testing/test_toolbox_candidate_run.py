import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-candidate-run.py"
sys.path.insert(0, str(TOOL.parent))
spec = importlib.util.spec_from_file_location("_candidate_run_test", TOOL)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class CandidateRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "src"
        self.scratch = self.root / "scratch"
        self.project.mkdir()
        self.scratch.mkdir()
        self.source = self.project / "sample.py"
        self.source.write_bytes(b"print(41)\n")
        self.patch = self.root / "change.diff"
        self.patch.write_bytes(b"--- a/sample.py\n+++ b/sample.py\n@@ -1 +1 @@\n-print(41)\n+print(42)\n")
        self.expected = self.root / "value.json"
        self.expected.write_text(json.dumps("42\n"), encoding="utf-8")
        self.image = self.root / "fake.tar"
        self.image.write_bytes(b"test only")
        self.sha = "a" * 64
        Path(str(self.image) + ".sha256").write_text(self.sha)
        self.engine = self.root / "pwsh.exe"
        self.engine.write_bytes(b"not an executable")
        self.runner = self.root / "New-BuildSandbox.ps1"
        self.runner.write_text("not run")
        lib = self.root / "lib/build-sandbox"
        lib.mkdir(parents=True)
        (lib / "runner.py").write_text("not run")

    def call(self, *flags):
        args = [sys.executable, "-B", str(TOOL), "--root", str(self.project), "--patch",
                str(self.patch), "--scratch", str(self.scratch), "--engine", str(self.engine),
                "--runner", str(self.runner), "--image", str(self.image), "--image-sha256", self.sha,
                "--sandbox-storage", str(self.root), "--file", "sample.py", "--name", "sample",
                "--expect-stdout", str(self.expected), *flags]
        result = subprocess.run(args, capture_output=True, timeout=12)
        return result.returncode, json.loads(result.stdout)

    def test_preview_binds_inputs_and_direct_execution_refuses(self):
        a, report = self.call()
        if a and "less free space" in report.get("error", ""):
            self.skipTest("test filesystem cannot fit the sandbox planning reserve")
        self.assertEqual((a, report["status"], report["executed"]), (0, "planned", False))
        self.assertFalse(list(self.scratch.iterdir()))
        self.expected.write_text(json.dumps("43\n"))
        self.assertNotEqual(self.call()[1]["plan_sha256"], report["plan_sha256"])
        b, refused = self.call("--execute", "--approve-sha256", report["plan_sha256"])
        self.assertEqual((b, refused["status"]), (2, "unverified"))
        self.assertFalse(list(self.scratch.iterdir()))

    def test_image_digest_sidecar_failure(self):
        Path(str(self.image) + ".sha256").write_text("b" * 64)
        self.assertEqual(self.call()[0], 2)
        self.assertFalse(list(self.scratch.iterdir()))

    def mock_proof(self, wrong=False):
        job = self.scratch / "proof-job"
        result = self.scratch / "proof-result"
        (result / "steps").mkdir(parents=True)
        sources = {"baseline.py": b"print(41)\n", "candidate.py": b"print(42)\n",
                   "expected.bin": b"42\n", "probe.py": b"sample"}
        jobdef = {"steps": [{"name": k} for k in ("python-syntax", "baseline-differs", "candidate-matches")]}
        rows = []
        for i, step in enumerate(jobdef["steps"], 1):
            name = step["name"]
            row = {"name": name, "exitCode": int(wrong and i == 3), "timedOut": False,
                   "error": None, "passed": not (wrong and i == 3)}
            for kind in ("stdout", "stderr"):
                row[kind] = f"steps/{i:02d}-{name}.{kind}.log"
                (result / row[kind]).write_bytes(b"")
            if i >= 2:
                (result / row["stdout"]).write_bytes(tool.STAGE.encode(
                    {"status": "pass" if row["passed"] else "mismatch",
                     "matched_expected": i == 3 and not wrong, "stdout_bytes": 3}))
            rows.append(row)
        host = {"jobFolder": str(job), "destination": str(result), "image": str(self.image),
                "imageIntegrity": "Sha256Verified", "runnerExitCode": 2 if wrong else 0,
                "passed": not wrong, "timedOut": False, "cleanup": "Unregistered", "error": None,
                "source": {"Files": len(sources), "Bytes": sum(len(v) for v in sources.values())},
                "summary": {"schemaVersion": 1, "passed": not wrong, "error": None,
                            "network": "disabled", "devtoolsMounted": False, "steps": rows}}
        return host, 2 if wrong else 0, result, job, self.image, jobdef, sources

    def test_verified_pass_and_refused_tampered_receipts(self):
        fixture = self.mock_proof()
        self.assertTrue(tool.verify_result(*fixture)[-1]["matched_expected"])
        host = fixture[0]
        host["summary"]["network"] = "enabled"
        with self.assertRaises(ValueError):
            tool.verify_result(*fixture)
        host["summary"]["network"] = "disabled"
        (fixture[2] / host["summary"]["steps"][2]["stdout"]).write_bytes(b'{"matched_expected":false}')
        with self.assertRaises(ValueError):
            tool.verify_result(*fixture)

    def test_valid_wrong_output_is_failure_not_missing_evidence(self):
        rows = tool.verify_result(*self.mock_proof(wrong=True))
        self.assertEqual(rows[-1]["exit_code"], 1)
        self.assertFalse(rows[-1]["matched_expected"])

    @unittest.skipUnless(sys.platform == "win32", "Windows sharing flags")
    def test_windows_hold_prevents_change(self):
        with tool.hold_files((self.source,)):
            self.assertEqual(self.source.read_bytes(), b"print(41)\n")
            with self.assertRaises(OSError):
                self.source.write_bytes(b"no")
        self.source.write_bytes(b"released")


if __name__ == "__main__":
    unittest.main()
