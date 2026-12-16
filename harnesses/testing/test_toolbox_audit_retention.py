import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-audit-retention.py"
STAMP = "2000-01-01T00:00:00+00:00"


class Retention(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def old_run(self, number, *, finish=True, extra=None):
        path = self.root / ("run-" + f"{number:032x}")
        path.mkdir()
        (path / "start.json").write_text(json.dumps({"kind": "tool-start", "at": STAMP}))
        if finish:
            (path / "finish.json").write_text(json.dumps({"kind": "tool-finish", "at": STAMP,
                "status": "finished", "exit_code": 0, "elapsed_ms": 7}))
        # Invalid UTF-8 is intentional. The tool must never read this record.
        (path / "prompt.json").write_bytes(b"\xff DO NOT PRINT THIS")
        if extra:
            (path / extra).write_text("unexpected")
        stamp = 946684800 + number
        for item in [*path.iterdir(), path]:
            os.utime(item, (stamp, stamp))
        return path

    def call(self, *flags):
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--audit-root", str(self.root),
                            *flags], capture_output=True, timeout=10)
        self.assertNotIn(str(self.root), p.stdout.decode())
        self.assertNotIn("DO NOT PRINT THIS", p.stdout.decode())
        return p.returncode, json.loads(p.stdout)

    def test_inventory_redacts_ids_and_plan_keeps_recent_and_incomplete(self):
        oldest = self.old_run(1)
        self.old_run(2)
        self.old_run(3, finish=False)
        self.old_run(4, extra="foreign-name")
        (self.root / "private-root-item").mkdir()
        code, result = self.call("--keep-newest", "1")
        self.assertEqual(code, 0)
        self.assertEqual(result["runs"], {"completed": 2, "incomplete": 1, "unexpected": 1})
        self.assertEqual(result["unexpected_entries"], 2)
        self.assertNotIn(oldest.name, json.dumps(result))
        self.assertEqual(result["retention"]["candidate_count"], 1)
        self.assertGreater(result["oldest_completed_age_days"], 30)
        code, result = self.call("--keep-newest", "1", "--plan")
        self.assertEqual(code, 0)
        self.assertEqual(result["candidate_run_ids"], [oldest.name])
        self.assertFalse(result["deleted"])
        self.assertTrue((oldest / "prompt.json").exists())

    def test_newest_file_and_unfinished_child_protect_run(self):
        first = self.old_run(1)
        (first / "prompt.json").touch()
        second = self.old_run(2)
        (second / ("child-" + "1" * 32 + "-start.json")).write_text("{}")
        code, result = self.call("--keep-newest", "0", "--plan")
        self.assertEqual(code, 0)
        self.assertEqual(result["runs"]["incomplete"], 1)
        self.assertEqual(result["candidate_run_ids"], [])

    def test_link_and_malformed_completion_are_not_eligible(self):
        first = self.old_run(1)
        os.link(first / "prompt.json", first / "prompt-refused.json")
        second = self.old_run(2)
        (second / "finish.json").write_text('{"kind":"tool-finish","kind":"tool-finish"}')
        code, result = self.call("--keep-newest", "0", "--plan")
        self.assertEqual(code, 0)
        self.assertEqual(result["runs"]["unexpected"], 2)
        self.assertEqual(result["candidate_run_ids"], [])


if __name__ == "__main__":
    unittest.main()
