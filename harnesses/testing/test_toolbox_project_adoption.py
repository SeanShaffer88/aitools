import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-project-adoption.py"
GUIDE = "https://github.com/SeanShaffer88/aitools/blob/main/docs/LOCAL-TOOLBOX.md"
BEGIN = "<!-- toolbox-contract:begin -->"
END = "<!-- toolbox-contract:end -->"
DOC = f"{BEGIN}\nUse the [guide]({GUIDE}).\n{END}\n"


class Adoption(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.project = self.root / "sample"
        self.project.mkdir()
        self.inventory = self.root / "inventory.json"
        self.row = {"name": "Sample", "root": str(self.project), "gate": "checks/gate.toml"}

    def run_check(self, rows=None):
        self.inventory.write_text(json.dumps({"schema": 1, "projects": rows or [self.row]}),
                                  encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--inventory", str(self.inventory)],
                           capture_output=True, timeout=10)
        return p.returncode, json.loads(p.stdout)

    def test_present_is_not_executed_or_passed(self):
        (self.project / "AGENTS.md").write_text(DOC, encoding="utf-8")
        (self.project / "checks").mkdir()
        gate = self.project / "checks/gate.toml"
        gate.write_text("not TOML, but presence only")
        code, answer = self.run_check()
        self.assertEqual(code, 0)
        self.assertEqual(answer["projects"][0], {"project": "Sample", "handoff": "present",
                         "gate_file": "present", "gate_executed": False, "gate_passed": None})
        self.assertNotIn(str(self.project), json.dumps(answer))

    def test_link_must_be_between_unique_exact_markers(self):
        for doc in (f"{BEGIN}\n{END}\n[guide]({GUIDE})",
                    DOC.replace(GUIDE, GUIDE + ".old"), DOC + DOC, DOC.replace(BEGIN, " " + BEGIN)):
            (self.project / "AGENTS.md").write_text(doc, encoding="utf-8")
            self.assertEqual(self.run_check()[1]["projects"][0]["handoff"], "absent")

    def test_absent_files_and_unknown_root(self):
        row = self.run_check()[1]["projects"][0]
        self.assertEqual((row["handoff"], row["gate_file"]), ("absent", "absent"))
        self.row["root"] = str(self.root / "missing")
        row = self.run_check()[1]["projects"][0]
        self.assertEqual((row["handoff"], row["gate_file"]), ("unknown", "unknown"))

    def test_gate_optional_and_forbidden_traversal(self):
        del self.row["gate"]
        self.assertEqual(self.run_check()[1]["projects"][0]["gate_file"], "unknown")
        for path in ("../gate.toml", "x//gate.toml", "x\\gate.toml", "NUL.txt"):
            self.row["gate"] = path
            self.assertEqual(self.run_check()[0], 2)

    def test_duplicate_project_and_linked_agents(self):
        self.assertEqual(self.run_check([self.row, {**self.row, "name": "sample"}])[0], 2)
        target = self.root / "external.md"
        target.write_text(DOC, encoding="utf-8")
        try:
            (self.project / "AGENTS.md").hardlink_to(target)
        except OSError as exc:
            self.skipTest(f"cannot create hard link: {exc}")
        self.assertEqual(self.run_check()[1]["projects"][0]["handoff"], "unknown")


if __name__ == "__main__":
    unittest.main()
