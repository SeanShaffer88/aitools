import importlib.util
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-fixture-provenance.py"
spec = importlib.util.spec_from_file_location("provenance", TOOL)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Provenance(unittest.TestCase):
    def test_tracked_testing_fixtures_have_reviewed_bytes(self):
        tracked = subprocess.check_output(
            ["git", "ls-files", "-z", "--", "fixtures/testing/"],
            cwd=module.ROOT, timeout=15
        ).decode("utf-8").split("\0")
        inventory_name = module.INVENTORY.relative_to(module.ROOT).as_posix()
        names = sorted(set(filter(None, tracked)) - {inventory_name})
        inventory = json.loads(module.INVENTORY.read_text(encoding="utf-8"))["sha256_options"]
        self.assertEqual(names, sorted(inventory))
        self.assertTrue(names)
        for start in range(0, len(names), 64):
            outcomes = module.inspect(module.ROOT, inventory, names[start:start + 64])
            self.assertEqual([], [entry for entry in outcomes if entry["provenance"] != "synthetic"])

    def test_cli_positive_and_unknown(self):
        for name, status, marker in [
            ("toolbox-workers/sample.py", 0, "SYNTHETIC INPUTS ONLY"),
            ("unclassified.txt", 1, "INPUT PROVENANCE NOT VERIFIED"),
            ("../outside.txt", 2, "canonical"),
        ]:
            call = subprocess.run([sys.executable, "-B", str(TOOL), "fixtures/testing/" + name],
                                  capture_output=True, text=True, timeout=15)
            self.assertEqual(call.returncode, status, call.stdout + call.stderr)
            self.assertIn(marker, call.stdout + call.stderr)

    def test_changed_bytes_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            name = "fixtures/testing/sample.py"
            p = root / name
            p.parent.mkdir(parents=True)
            p.write_bytes(b"changed")
            result = module.inspect(root, {name: [hashlib.sha256(b"original").hexdigest()]}, [name])
            self.assertEqual(result[0]["provenance"], "not-verified")


    def test_link_does_not_claim_the_target_is_synthetic(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            name = "fixtures/testing/sample.py"
            link = root / name
            target = root / "outside.py"
            target.write_bytes(b"approved contents")
            link.parent.mkdir(parents=True)
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("Symbolic links are not available on this account")
            digest = hashlib.sha256(b"approved contents").hexdigest()
            self.assertEqual(module.inspect(root, {name: [digest]}, [name])[0]["provenance"], "not-verified")

    @unittest.skipUnless(os.name == "nt" and shutil.which("pwsh"), "Windows junction test")
    def test_windows_junction_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fixture_parent = root / "fixtures"
            fixture_parent.mkdir()
            target = root / "target"
            target.mkdir()
            (target / "sample.py").write_bytes(b"approved contents")
            junction = fixture_parent / "testing"
            command = ("$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
                       "-Path $env:FIXTURE_TEST_LINK -Target $env:FIXTURE_TEST_TARGET | Out-Null")
            proc = subprocess.run(
                ["pwsh", "-NoProfile", "-Command", command], timeout=15, capture_output=True,
                env=dict(os.environ, FIXTURE_TEST_LINK=str(junction), FIXTURE_TEST_TARGET=str(target))
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            try:
                digest = hashlib.sha256(b"approved contents").hexdigest()
                name = "fixtures/testing/sample.py"
                self.assertEqual(module.inspect(root, {name: [digest]}, [name])[0]["provenance"], "not-verified")
            finally:
                junction.rmdir()
            self.assertTrue((target / "sample.py").is_file())
    def test_request_limit(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError, "1 to 64"):
                module.inspect(Path(d), {}, ["fixtures/testing/example.txt"] * 65)

if __name__ == "__main__":
    unittest.main()
