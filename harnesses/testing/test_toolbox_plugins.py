import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-plugins.py"


class Plugins(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.recipe = {"schema": 1, "id": "suite", "adapter": "junit-evidence",
                       "inputs": {"report": "report.xml", "required": "need.txt"}}
        (self.root / "report.xml").touch()
        (self.root / "need.txt").touch()

    def save(self, name="recipe.json"):
        (self.root / name).write_text(json.dumps(self.recipe), encoding="utf-8")

    def call(self, *args):
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--catalog", str(self.root), *args],
                           capture_output=True, timeout=10)
        return p.returncode, json.loads(p.stdout)

    def test_list_validate_preview(self):
        self.save()
        self.assertEqual(self.call("list"), self.call("validate"))
        rc, result = self.call("preview", "suite", "--evidence-root", str(self.root))
        self.assertEqual(rc, 0)
        self.assertFalse(result["executed"])
        self.assertEqual(len(result["definition_sha256"]), 64)

    def test_conflicting_id(self):
        self.save()
        self.save("second.json")
        code, report = self.call("list")
        self.assertEqual(code, 2)
        self.assertIn("conflicting recipe", report["reason"])

    def test_unknown_fields_and_adapter_and_traversal(self):
        self.recipe["command"] = "echo not allowed"
        self.save()
        self.assertEqual(self.call("validate")[0], 2)
        del self.recipe["command"]
        self.recipe["adapter"] = "shell"
        self.save()
        self.assertEqual(self.call("validate")[0], 2)
        self.recipe["adapter"] = "junit-evidence"
        self.recipe["inputs"]["report"] = "../escape.xml"
        self.save()
        self.assertEqual(self.call("validate")[0], 2)

    def test_duplicate_json_key_and_missing_evidence(self):
        self.save()
        (self.root / "report.xml").unlink()
        self.assertEqual(self.call("preview", "suite", "--evidence-root", str(self.root))[0], 2)
        (self.root / "recipe.json").write_text('{"schema":1,"schema":1}', encoding="utf-8")
        self.assertEqual(self.call("validate")[0], 2)

    def test_hardlinked_evidence(self):
        self.save()
        path = self.root / "alias.xml"
        try:
            path.hardlink_to(self.root / "report.xml")
        except OSError as exc:
            self.skipTest(f"cannot create hard link: {exc}")
        self.assertEqual(self.call("preview", "suite", "--evidence-root", str(self.root))[0], 2)


    def test_run_approved_junit_and_refuse_changed_evidence(self):
        self.save()
        xml = '<testsuite><testcase classname="fixture" name="pass"/></testsuite>'
        (self.root / "report.xml").write_text(xml, encoding="utf-8")
        (self.root / "need.txt").write_text(json.dumps([["fixture","pass"]]), encoding="utf-8")
        common = ("suite", "--evidence-root", str(self.root))
        rc, plan = self.call("preview", *common)
        self.assertEqual(rc, 0)
        approved = ("run", *common, "--approve-sha256", plan["plan_sha256"])
        self.assertEqual(self.call(*approved)[1]["status"], "evidence-matched")
        (self.root / "report.xml").write_text(xml.replace("name=\"pass\"", "name=\"other\""))
        code, result = self.call(*approved)
        self.assertEqual((code, result["executed"]), (2, False))


if __name__ == "__main__":
    unittest.main()
