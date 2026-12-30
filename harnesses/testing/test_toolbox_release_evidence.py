import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-release-evidence.py"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Join(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.stage = self.root / "stage"
        self.stage.mkdir()
        self.evidence = self.root / "evidence"
        self.evidence.mkdir()
        self.zip = self.stage / "sample.zip"
        self.zip.write_bytes(b"synthetic package")
        self.log = self.evidence / "result.json"
        self.log.write_bytes(b'{"synthetic":true}')
        name, h = self.zip.name, sha(self.zip.read_bytes())
        commit = "a" * 40
        self.report = {"schema_version": 1, "candidate_sha": commit, "expected_sha": commit,
                       "commit_matches": True, "artifact_hashes_match": True,
                       "release_readiness_determined": False,
                       "artifacts": [dict(path=name, sha256=h, actual_sha256=h,
                                          size_bytes=self.zip.stat().st_size, status="match")],
                       "checks": [dict(id="clean-install", status="passed", artifact=name,
                                       artifact_sha256=h, context_sha256="c"*64, observation={
                                           "result": "pass", "artifact_sha256": h,
                                           "context_sha256": "c"*64, "evidence_ref": "install-result"})]}
        self.policy = {"schema": 1, "candidate_sha": commit,
                       "required_checks": ["clean-install"], "evidence": {
                           "install-result": {"file": self.log.name, "sha256": sha(self.log.read_bytes())}}}
        self.report_path = self.root / "report.json"
        self.policy_path = self.root / "policy.json"
        self.write()

    def write(self):
        data = json.dumps(self.report).encode()
        self.report_path.write_bytes(data)
        self.policy["report_sha256"] = sha(data)
        self.policy_path.write_text(json.dumps(self.policy), encoding="utf-8")

    def invoke(self):
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--report", str(self.report_path),
                            "--policy", str(self.policy_path), "--staged-root", str(self.stage),
                            "--evidence-root", str(self.evidence)], capture_output=True, timeout=10)
        self.assertNotIn(str(self.root), p.stdout.decode())
        return p.returncode, json.loads(p.stdout)

    def test_join_exact(self):
        rc, doc = self.invoke()
        self.assertEqual(rc, 0)
        self.assertEqual(doc["status"], "matching_records")
        self.assertFalse(doc["release_readiness_determined"])

    def test_older_report_cannot_be_reused_for_current_candidate(self):
        self.policy["candidate_sha"] = "b"*40
        self.write()
        rc, doc = self.invoke()
        self.assertEqual(rc, 1)
        self.assertEqual(doc["reason"], "wrong_revision_or_artifacts")
        self.assertFalse(doc["release_readiness_determined"])

    def test_hosted_reports_cannot_fill_missing_native_check(self):
        row = self.report["checks"][0]
        row["id"] = "hosted-build"
        self.policy["required_checks"] = ["hosted-build", "native-editor-ready"]
        self.write()
        rc, doc = self.invoke()
        self.assertEqual(rc, 1)
        self.assertEqual(doc["reason"], "checklist_mismatch")
        self.report["checks"].append({"id": "native-editor-ready", "status": "not_run"})
        self.write()
        rc, doc = self.invoke()
        self.assertEqual(rc, 1)
        self.assertEqual(doc["reason"], "required_check_missing_failed_or_stale")
        self.assertFalse(doc["release_readiness_determined"])

    def test_changed_missing_and_replaced_bytes(self):
        self.report_path.write_bytes(self.report_path.read_bytes() + b" ")
        self.assertEqual(self.invoke()[0], 1)
        self.write()
        self.log.write_bytes(b"tampered")
        self.assertEqual(self.invoke()[0], 1)
        self.log.write_bytes(b'{"synthetic":true}')
        self.zip.write_bytes(b"replaced")
        self.assertEqual(self.invoke()[0], 1)
        self.log.unlink()
        self.assertEqual(self.invoke()[0], 1)

    def test_stale_or_omitted_required_check(self):
        self.report["checks"][0]["status"] = "stale"
        self.write()
        self.assertEqual(self.invoke()[0], 1)
        self.report["checks"][0]["status"] = "passed"
        self.policy["required_checks"].append("uninstall")
        self.write()
        self.assertEqual(self.invoke()[0], 1)


if __name__ == "__main__":
    unittest.main()
