import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-find.py"
MODULE = runpy.run_path(str(TOOL))


class Find(unittest.TestCase):
    def call(self, *args):
        return subprocess.run([sys.executable, "-B", str(TOOL), *args],
                              capture_output=True, text=True, timeout=10)

    def test_live_catalog(self):
        call = self.call("check-junit-evidence", "--limit", "1")
        self.assertEqual(call.returncode, 0, call.stderr)
        data = json.loads(call.stdout)
        self.assertEqual(data["results"][0]["path"], "tools/testing/check-junit-evidence.py")
        self.assertIn("not installation readiness", data["notice"])

    def test_invalid_and_no_match(self):
        self.assertEqual(self.call("unmatchedzxqpromised").returncode, 1)
        self.assertEqual(self.call("queue", "--limit", "13").returncode, 2)
        self.assertEqual(self.call("queue", "--catalog", "somewhere.json").returncode, 2)
        self.assertEqual(self.call("queue", "--query", "other").returncode, 2)

    def test_synthetic_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "compact.json"
            rows = [["tools/testing/alpha.py", "testing", "verified widget", ["linux"], []],
                    ["tools/testing/widget.py", "testing", None, None, None]]
            def write():
                path.write_text(json.dumps(dict(schema=1, columns=MODULE["COLUMNS"], tools=rows)),
                                encoding="utf-8")
            write()
            catalog = MODULE["load_index"](path)
            hit = MODULE["search"](catalog, "widget", None, None, 1)
            self.assertTrue(hit["truncated"])
            self.assertEqual(hit["results"][0]["path"], rows[1][0])
            self.assertIsNone(hit["results"][0]["requires"])
            self.assertEqual(MODULE["search"](catalog, "widget", None, "linux", 5)["match_count"], 1)
            rows[0][0] = "tools/../other.py"
            write()
            with self.assertRaises(ValueError):
                MODULE["load_index"](path)


if __name__ == "__main__":
    unittest.main()
