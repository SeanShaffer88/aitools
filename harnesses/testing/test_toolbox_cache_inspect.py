import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[2] / "tools/testing"


class CacheInspect(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root, self.cache = base / "src", base / "cache"
        self.root.mkdir()
        self.cache.mkdir()
        self.file = self.root / "one.py"
        self.file.write_text("answer = 42\n")
        self.man = self.root / "jobs.json"
        self.man.write_text(json.dumps({"schema": 1, "allow": ["one.py"], "jobs": [
            {"id": "syntax", "kind": "python-parse", "options": {"file": "one.py"}}]}))

    def call(self, tool, *flags):
        p = subprocess.run([sys.executable, "-B", str(TOOLS / tool), str(self.man),
                            "--root", str(self.root), "--cache-dir", str(self.cache), *flags],
                           capture_output=True, timeout=15)
        return p.returncode, json.loads(p.stdout)

    def inspect(self):
        return self.call("toolbox-cache-inspect.py")

    def test_real_cache_usable_then_stale_and_unchanged(self):
        rc, preview = self.call("toolbox-workers.py", "--workers", "1")
        self.assertEqual(rc, 0)
        self.assertEqual(self.call("toolbox-workers.py", "--workers", "1", "--execute",
                                   "--approve-sha256", preview["plan_sha256"])[0], 0)
        path = next(self.cache.iterdir())
        old = path.read_bytes(), path.stat().st_mtime_ns
        rc, out = self.inspect()
        self.assertEqual(rc, 0)
        self.assertEqual(out["counts"]["usable"], 1)
        self.assertFalse(out["certifies_pass"])
        self.file.write_text("answer = 43\n")
        self.assertEqual(self.inspect()[1]["counts"]["stale"], 1)
        self.assertEqual((path.read_bytes(), path.stat().st_mtime_ns), old)

    def test_corrupt_unknown_and_bounded(self):
        invalid = self.cache / ("a" * 64 + ".json")
        invalid.write_text('{"schema":1,"schema":1}')
        (self.cache / ("b" * 64 + ".json")).write_text('{"schema":99}')
        (self.cache / "foreign.log").write_text("synthetic")
        self.assertEqual(self.inspect()[1]["counts"],
                         {"usable": 0, "stale": 0, "corrupt": 1, "unknown": 2})
        for i in range(256):
            (self.cache / str(i)).touch()
        rc, out = self.inspect()
        self.assertEqual((rc, out["status"]), (2, "partial"))
        self.assertFalse(out["changes_made"])


if __name__ == "__main__":
    unittest.main()
