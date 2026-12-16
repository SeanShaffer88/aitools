import unittest
import tempfile
from pathlib import Path
import subprocess
import sys
import json

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-patch-check.py"
PATCH = "--- a/sample.txt\n+++ b/sample.txt\n@@ -2 +2 @@\n-old\n+new\n"

class PatchCheck(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root = Path(box.name)
        self.target = self.root/"sample.txt"
        self.target.write_bytes(b"first\r\nold\r\nlast\r\n")

    def run_check(self, patch=PATCH, n=0, allow="sample.txt"):
        fname = self.root/"candidate.diff"
        fname.write_text(patch, encoding="utf-8")
        proc = subprocess.run([sys.executable,str(TOOL),str(fname),"--root",str(self.root),
                               "--allow",allow,"--max-offset",str(n)],capture_output=True,timeout=10)
        return proc.returncode, json.loads(proc.stdout)

    def test_exact_no_write(self):
        rc, doc = self.run_check()
        self.assertEqual(rc, 0)
        self.assertEqual(doc["targets"][0]["hunks"][0]["offset"],0)
        self.assertEqual(self.target.read_bytes(),b"first\r\nold\r\nlast\r\n")

    def test_git_headers_must_match(self):
        index = "index 1234abcd..4321dcba 100644\n"
        good = "diff --git a/sample.txt b/sample.txt\n" + index + PATCH
        self.assertEqual(self.run_check(good)[0],0)
        self.assertEqual(self.run_check(good.replace("diff --git a/sample", "diff --git a/other"))[0],1)

    def test_shift_requires_positive_bound(self):
        self.target.write_bytes(b"first\nextra\nold\nlast\n")
        self.assertEqual(self.run_check()[0],1)
        rc, doc = self.run_check(n=1)
        self.assertEqual(rc,0)
        self.assertEqual(doc["targets"][0]["hunks"][0]["offset"],1)

    def test_repeat_refuses_even_nominal_match(self):
        self.target.write_bytes(b"first\nold\nold\n")
        self.assertEqual(self.run_check(n=1)[0],1)

    def test_missing_and_unapproved_paths(self):
        self.assertEqual(self.run_check(allow="other.txt")[0],1)
        self.target.unlink()
        self.assertEqual(self.run_check()[0],1)

    def test_overlap_counts_traversal_and_unanchored(self):
        overlap = PATCH + "@@ -2 +2 @@\n-old\n+other\n"
        self.assertEqual(self.run_check(overlap)[0],1)
        self.assertEqual(self.run_check(PATCH.replace("-2 +2","-2,2 +2"))[0],1)
        self.assertEqual(self.run_check(PATCH.replace("sample","../sample"))[0],1)
        self.assertEqual(self.run_check(PATCH.replace("@@ -2 +2 @@\n-old","@@ -1,0 +2 @@"))[0],1)

    def test_empty_tab_and_final_line_marker_in_local_draft(self):
        original = b"first\r\nold\r\nlast\r\n"
        self.target.write_bytes(original)
        p = ("--- a/sample.txt\t\n+++ b/sample.txt\t\n@@ -3 +3 @@\n-last\n+replacement\n"
             "\\ No newline at end of file\n")
        rc, result = self.run_check(p)
        self.assertEqual(rc, 0)
        self.assertTrue(result["targets"][0]["hunks"][0]["new_no_final_newline"])
        self.assertEqual(self.target.read_bytes(), original)
        self.assertEqual(self.run_check(p.replace("-3 +3", "-2 +2").replace("-last", "-old"))[0], 1)

    def test_original_missing_final_newline_requires_marker(self):
        self.target.write_bytes(b"first\nold")
        self.assertEqual(self.run_check()[0], 1)
        p = ("--- a/sample.txt\n+++ b/sample.txt\n@@ -2 +2 @@\n-old\n"
             "\\ No newline at end of file\n+new\n")
        rc, result = self.run_check(p)
        self.assertEqual(rc, 0)
        self.assertTrue(result["targets"][0]["hunks"][0]["old_no_final_newline"])
        self.assertEqual(self.target.read_bytes(), b"first\nold")

    def test_offsets_refer_to_original_lines_after_insertion(self):
        p = "--- a/sample.txt\n+++ b/sample.txt\n@@ -1 +1,2 @@\n first\n+extra\n@@ -2 +3 @@\n-old\n+new\n"
        rc, doc = self.run_check(p)
        self.assertEqual(rc,0)
        self.assertEqual([h["match_line"] for h in doc["targets"][0]["hunks"]],[1,2])

if __name__ == "__main__":
    unittest.main()
