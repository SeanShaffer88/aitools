import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-ready.py"
VERSION = re.search(r'^VERSION = "([^"]+)"',
                    TOOL.with_name("toolbox_run_control.py").read_text(), re.M)[1]
CHILDREN = ("dev-headroom", "gaterunner", "local-helper-handoff", "publishpilot", "portableprofiles")


def pin(path):
    return {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


class Ready(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.entry = self.root / "sample.py"
        self.entry.write_text("raise SystemExit('readiness must not run this')\n")
        self.lock = self.root / "lock.json"
        self.config = self.root / "config.json"
        self.write_json(self.lock, {
            "schema": 1, "version": VERSION, "python": pin(Path(sys.executable).resolve()),
            "tools": {"sample": {"kind": "python", "entry": pin(self.entry), "requires": [],
                                 "uses_prompt_audit": False}},
            "child_pins": [pin(self.entry)]})
        self.catalog = {name: str(self.entry) for name in (*CHILDREN, "sample")}
        self.write_catalog()

    def write_json(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_catalog(self):
        self.write_json(self.config, {"schema": 1, "tools": self.catalog})

    def run_tool(self, *args, text=False):
        result = subprocess.run([sys.executable, "-B", str(TOOL), "--lock", str(self.lock),
                                 "--config", str(self.config), "--work-dir", str(self.root),
                                 "--min-free-gib", "0", *args], capture_output=True, timeout=10)
        return result.returncode, result.stdout.decode() if text else json.loads(result.stdout)

    def test_ready_is_read_only_with_actionable_text(self):
        before = sorted(self.root.iterdir())
        code, report = self.run_tool()
        self.assertEqual(code, 0)
        self.assertEqual(report["status"], "ready")
        self.assertFalse(report["job_started"])
        self.assertEqual(report["sandbox"]["status"], "not_configured")
        self.assertIn("ready", self.run_tool("--text", text=True)[1])
        self.assertEqual(sorted(self.root.iterdir()), before)

    def test_changed_pin_and_replaced_catalog_path_are_refused(self):
        alt = self.root / "alternate.py"
        alt.write_text("pass")
        self.catalog["sample"] = str(alt)
        self.write_catalog()
        code, report = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("Registered path differs from the pin: sample", report["issues"])
        self.entry.write_text("pass")
        code, report = self.run_tool()
        self.assertEqual(code, 1)
        self.assertTrue(any("pin failed" in issue for issue in report["issues"]))

    def test_required_unpinned_and_missing_tool_paths(self):
        self.catalog["gaterunner"] = str(self.root / "missing")
        self.write_catalog()
        code, report = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("Required tool path is not pinned: gaterunner", report["issues"])
        self.assertIn("Registered tool file is missing: gaterunner", report["issues"])

    def test_sandbox_header_compared_without_reading_image_bytes(self):
        image = self.root / "fixture.tar"
        image.write_bytes(b"fixture only")
        digest = pin(image)["sha256"]
        Path(str(image) + ".sha256").write_text(digest.upper() + "\n")
        opts = ("--sandbox-image", str(image), "--sandbox-drive", str(self.root),
                "--image-sha256", digest)
        code, report = self.run_tool(*opts)
        # Test rooms with less disk space cannot qualify the image.
        if shutil_free(self.root) < (2 * 1024 ** 3 + len(b"fixture only") * 2):
            self.assertEqual(report["sandbox"]["status"], "check_failed")
            return
        self.assertEqual(code, 0)
        self.assertFalse(report["sandbox"]["image_bytes_verified"])
        self.assertTrue(self.run_tool(*opts, "--verify-image")[1]["sandbox"]["image_bytes_verified"])
        image.write_bytes(b"changed")
        self.assertEqual(self.run_tool(*opts)[0], 0)
        code, report = self.run_tool(*opts, "--verify-image")
        self.assertEqual(code, 1)
        self.assertIn("bytes do not match", report["sandbox"]["reason"])

    def test_invalid_catalog_refuses_without_starting(self):
        self.config.write_text("{}")
        code, report = self.run_tool()
        self.assertEqual(code, 2)
        self.assertFalse(report["job_started"])


    def test_daily_sample_build_check_and_refusal(self):
        sample = TOOL.parents[2] / "fixtures/testing/toolbox-daily-rehearsal"
        for name in ("hello.py", "rehearse.py"):
            (self.root / name).write_bytes((sample / name).read_bytes())
        args = [sys.executable, "-B", str(self.root / "rehearse.py")]
        first = subprocess.run([*args, "build"], capture_output=True, timeout=10)
        self.assertEqual(first.returncode, 0, first.stderr)
        check = subprocess.run([*args, "check"], capture_output=True, timeout=10)
        self.assertEqual(check.returncode, 0, check.stderr)
        receipt = json.loads(check.stdout)
        bundle = self.root / "dist/toolbox-sample.zip"
        before = bundle.read_bytes()
        again = subprocess.run([*args, "build"], capture_output=True, timeout=10)
        self.assertNotEqual(again.returncode, 0)
        self.assertEqual(bundle.read_bytes(), before)
        self.assertEqual(receipt["package_sha256"], pin(bundle)["sha256"])
        (self.root / "dist/SHA256SUMS.txt").write_text("not the digest\n")
        check = subprocess.run([*args, "check"], capture_output=True, timeout=10)
        self.assertNotEqual(check.returncode, 0)
        self.assertIn(b"Package digest does not match", check.stderr)


def shutil_free(path):
    from shutil import disk_usage
    return disk_usage(path).free


if __name__ == "__main__":
    unittest.main()
