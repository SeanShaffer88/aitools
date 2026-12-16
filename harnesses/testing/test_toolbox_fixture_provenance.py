import importlib.util
import hashlib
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


if __name__ == "__main__":
    unittest.main()
