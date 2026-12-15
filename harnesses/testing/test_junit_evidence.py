"""Exercise the published CLI using synthetic evidence only."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools/testing/check-junit-evidence.py"
FIX = ROOT / "fixtures/testing"
GOOD = (FIX / "junit-pass.xml").read_text(encoding="utf-8")


class EvidenceTests(unittest.TestCase):
    def test_synthetic_matrix(self):
        case = '<testcase classname="Demo" name="reopen" />'
        nested = GOOD.replace("<testsuite>", "<testsuites><testsuite>").replace(
            "</testsuite>", "</testsuite></testsuites>")
        for title, xml, result in (
            ("pass", GOOD, 0),
            ("nested", nested, 0),
            ("missing", GOOD.replace(case, ""), 1),
            ("skip", GOOD.replace(case, case[:-2] + "><skipped/></testcase>"), 1),
            ("failure", GOOD.replace(case, case[:-2] + "><failure/></testcase>"), 1),
            ("error", GOOD.replace(case, case[:-2] + "><error/></testcase>"), 1),
            ("duplicate", GOOD.replace(case, case * 2), 1),
            ("bad XML", "<testsuite>", 1),
            ("DTD", "<!DOCTYPE testsuite>" + GOOD, 1),
            ("suite skip", GOOD.replace("<testsuite>", '<testsuite skipped="1">'), 1),
            ("unsupported status", GOOD.replace(case, case[:-2] + 'status="notrun"/>'), 1),
            ("retry marker", GOOD.replace(case, case[:-2] + "><flakyFailure/></testcase>"), 1),
        ):
            with self.subTest(title=title), tempfile.TemporaryDirectory() as folder:
                report = Path(folder) / "report.xml"
                report.write_text(xml, encoding="utf-8")
                run = subprocess.run([sys.executable, str(TOOL), str(report),
                                      str(FIX / "junit-required.json")],
                                     capture_output=True, text=True, timeout=10)
                self.assertEqual(run.returncode, result, run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
