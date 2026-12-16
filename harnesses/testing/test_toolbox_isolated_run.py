import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-isolated-run.py"

def job(id, file, check="new"):
    return {"id":id,"replacements":[{"file":file,"old":"old","new":"new"}],
            "checks":[{"file":file,"kind":"once","text":check}]}

class IsolatedRun(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        for f in ("a.txt","b.txt"):
            (self.root/f).write_bytes(b"old\n")

    def call(self, jobs, *args, allow=("a.txt","b.txt")):
        r = self.root / "plan.json"
        r.write_text(json.dumps({"schema":1,"allow":list(allow),"jobs":jobs}), encoding="utf8")
        p = subprocess.run([sys.executable, str(SCRIPT), str(r),"--root", str(self.root),
                            "--workers","2", *args], capture_output=True, timeout=8)
        return p.returncode, json.loads(p.stdout)

    def test_parallel_proposals_never_edit_originals(self):
        rc, d = self.call([job("a","a.txt"),job("b","b.txt")])
        self.assertEqual(rc, 0)
        self.assertEqual(d["proposals"], [{"file":"a.txt","text":"new\n"},
                                          {"file":"b.txt","text":"new\n"}])
        self.assertEqual((self.root/"a.txt").read_bytes(), b"old\n")
        self.assertEqual((self.root/"b.txt").read_bytes(), b"old\n")

    def test_failed_check_discards_every_proposal(self):
        rc, d = self.call([job("a","a.txt"),job("b","b.txt","other")])
        self.assertEqual((rc,d["status"],d["proposals"]), (1,"discarded",[]))
        self.assertEqual((self.root/"a.txt").read_bytes(), b"old\n")

    def test_conflict_and_case_aliases_refused(self):
        self.assertEqual(self.call([job("a","a.txt"),job("b","a.txt")])[0],2)
        self.assertEqual(self.call([job("a","a.txt"),job("b","A.txt")],
                         allow=("a.txt","A.txt"))[0],2)

    def test_undeclared_files_and_traversal_refused(self):
        self.assertEqual(self.call([job("a","a.txt")],allow=("b.txt",))[0],2)
        self.assertEqual(self.call([job("a","../a.txt")],allow=("../a.txt",))[0],2)

    def test_ambiguous_anchor_and_dry_run(self):
        (self.root/"a.txt").write_bytes(b"old old\n")
        rc,d = self.call([job("a","a.txt")],"--dry-run")
        self.assertEqual((rc,d["status"]),(0,"planned"))
        self.assertEqual(self.call([job("a","a.txt")])[1]["jobs"][0]["status"],
                         "anchor_not_unique")

    def test_hardlink_refused(self):
        try:
            (self.root/"linked.txt").hardlink_to(self.root/"a.txt")
        except OSError:
            self.skipTest("Hard links unavailable")
        self.assertEqual(self.call([job("a","linked.txt")],allow=("linked.txt",))[0],2)

if __name__ == "__main__":
    unittest.main()
