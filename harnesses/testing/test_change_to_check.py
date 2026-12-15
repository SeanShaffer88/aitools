"""Exercise planner CLI on synthetic name-status data."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools/testing/change-to-check.py"
RECIPE = ROOT / "fixtures/testing/change-to-check.json"


class PlannerTests(unittest.TestCase):
    def test_cli_matrix(self):
        for raw, code, expected in (
            (b"M\0README.md\0", 0, ["docs", "release-review"]),
            (b"M\0packaging/setup.wxs\0M\0game/input/touch.gd\0", 0,
             ["touch-replay", "installer-lifecycle", "release-review"]),
            (b"R100\0packaging/old setup.wxs\0docs/test\nfile.md\0", 0,
             ["docs", "installer-lifecycle", "release-review"]),
            (b"D\0game/input/touch.gd\0", 0, ["touch-replay", "release-review"]),
            (b"A\0unmapped.txt\0", 1, ["release-review"]),
            (b"", 0, ["release-review"]),
            (b"M\0file.md", 2, []),
            (b"M\0../file.md\0", 2, []),
            (b"U\0README.md\0", 2, []),
        ):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as temp:
                diff = Path(temp) / "diff"
                diff.write_bytes(raw)
                proc = subprocess.run([sys.executable, str(TOOL), str(RECIPE), str(diff)],
                                      capture_output=True, text=True, timeout=10)
                self.assertEqual(proc.returncode, code, proc.stderr)
                if code != 2:
                    self.assertEqual([c["id"] for c in json.loads(proc.stdout)["checks"]], expected)

    def test_recipe_cannot_run_command(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            diff, recipe = root / "diff", root / "recipe"
            diff.write_bytes(b"")
            data = json.loads(RECIPE.read_text(encoding="utf-8"))
            data["checks"][0]["command"] = ["untrusted-command"]
            recipe.write_text(json.dumps(data), encoding="utf-8")
            proc = subprocess.run([sys.executable, str(TOOL), str(recipe), str(diff)],
                                  capture_output=True, text=True, timeout=10)
            self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
