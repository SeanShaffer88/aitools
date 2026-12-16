import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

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

    def test_reads_only_outer_records(self):
        spec = importlib.util.spec_from_file_location("retention_probe", TOOL)
        probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)
        run = self.old_run(1)
        for side in ("start", "finish"):
            (run / ("child-" + "a" * 32 + f"-{side}.json")).write_bytes(b"\xff")
        stamp = 946684801
        paths = sorted(run.iterdir())
        for p in [*paths, run]:
            os.utime(p, (stamp, stamp))
        first = [(p.read_bytes(), p.stat().st_mtime_ns) for p in paths]
        seen = []
        real_open = Path.open

        def outer_only(file, *args, **kwargs):
            seen.append(file.name)
            if file.name not in ("start.json", "finish.json"):
                raise AssertionError("retention opened a private record")
            return real_open(file, *args, **kwargs)

        with patch.object(Path, "open", outer_only):
            report = probe.inventory(self.root, 30, 0, True)
        self.assertEqual(seen, ["start.json", "finish.json"])
        self.assertEqual(report["candidate_run_ids"], [run.name])
        self.assertFalse(report["deleted"])
        self.assertEqual(first, [(p.read_bytes(), p.stat().st_mtime_ns) for p in paths])

    def test_boundary_refuses_entire_over_limit_plan(self):
        self.old_run(1)
        d = self.old_run(2)
        for i in range(254):
            for side in ("start", "finish"):
                (d / f"child-{i:032x}-{side}.json").write_bytes(b"")
        (d / "prompt-refused.json").write_bytes(b"")
        self.assertEqual(len(list(d.iterdir())), 512)
        code, data = self.call("--keep-newest", "0", "--plan")
        self.assertEqual(code, 0)
        self.assertEqual(data["runs"]["completed"], 2)
        (d / "foreign.dat").write_text("do not remove")
        code, data = self.call("--keep-newest", "0", "--plan")
        self.assertEqual(code, 2)
        self.assertEqual(data, {"schema": 1, "error": "invalid_unreadable_or_over_limit",
                                "deleted": False})
        self.assertEqual(len(list(d.iterdir())), 513)


if __name__ == "__main__":
    unittest.main()
