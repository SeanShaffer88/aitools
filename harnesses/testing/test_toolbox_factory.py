"""Synthetic factory reconciliation fixtures; no broker, project or queue execution."""
import copy
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

FILE = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-factory.py"
SPEC = importlib.util.spec_from_file_location("factory", FILE)
F = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(F)


class FactoryContract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / "state"
        self.state.mkdir()
        expiry = (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.graph = {"schema": 1, "expires_utc": expiry, "stages": [
            {"id": "syntax", "needs": [], "manifest": "parse.json", "estimate_seconds": 5},
            {"id": "text", "needs": ["syntax"], "manifest": "text.json", "estimate_seconds": 5}]}
        self.preview = {"schema": 1, "status": "planned", "originals_modified": False, "model_called": False,
                        "estimated_seconds": 10, "expires_utc": expiry, "plan_sha256": "a" * 64,
                        "stages": [{"id": x["id"], "needs": x["needs"], "estimate_seconds": 5, "worker_plan": "b" * 64,
                                    "checks": [{"kind": "python-parse" if x["id"] == "syntax" else "text-check",
                                                "file": "sample.py" if x["id"] == "syntax" else "message.txt"}]}
                                   for x in self.graph["stages"]]}
        self.plan = {"schema": "software-factory-plan/v1", "scope": "operator_queue_handoff_only",
                     "status": "pending-operator-execution", "queue_task": {"id": "fixture", "owner": "fixture-owner"},
                     "queue": self.preview, "queue_expires_utc": expiry, "state_dir": str(self.state), "next_operator_command": ["synthetic-operator-command"]}
        self.plan["plan_sha256"] = F.sha(F.canonical(self.plan))
        self.plan_path = self.root / "plan.json"
        self.plan_sha = self.write(self.plan_path, self.plan)
        self.review_path = self.root / "review.json"
        self.stdout_path = self.root / "stdout.json"
        self.receipt = self.state / ("queue-" + "c" * 32 + ".json")

    @staticmethod
    def write(path, obj):
        raw = F.canonical(obj)
        path.write_bytes(raw)
        return F.sha(raw)

    def observation(self, statuses=("passed", "passed"), overall="passed", code=0):
        rows = [{"id": x["id"], "status": status, "cached_checks": 0, "elapsed_ms": 1}
                for x, status in zip(self.preview["stages"], statuses)]
        value = {"schema": 1, "plan_sha256": self.preview["plan_sha256"], "originals_modified": False,
                 "model_called": False, "status": overall, "elapsed_ms": 2, "stages": rows}
        digest = self.write(self.receipt, value)
        stdout_sha = self.write(self.stdout_path, {**value, "receipt": self.receipt.name})
        review = {"schema": "factory-execution-review/v1", "classification": "synthetic",
                  "factory_plan_sha256": self.plan["plan_sha256"], "owner": "fixture-owner",
                  "command": self.plan["next_operator_command"], "original_exit": code,
                  "stdout": {"file": self.stdout_path.name, "sha256": stdout_sha}, "receipt_sha256": digest}
        return review

    def inspect(self, review):
        digest = self.write(self.review_path, review)
        return F.status(self.plan_path, self.plan_sha, self.review_path, digest)

    def test_preview_shape(self):
        F.validate_preview(self.preview, self.graph)

    def test_preview_stale_and_unknown(self):
        q, graph = copy.deepcopy(self.preview), copy.deepcopy(self.graph)
        q["expires_utc"] = graph["expires_utc"] = "2000-01-01T00:00:00Z"
        with self.assertRaises(F.Refused): F.validate_preview(q, graph)
        q = copy.deepcopy(self.preview); q["stages"][0]["checks"][0]["kind"] = "arbitrary-command"
        with self.assertRaises(F.Refused): F.validate_preview(q, self.graph)

    def test_preview_dependency_and_order(self):
        q = copy.deepcopy(self.preview); q["stages"].reverse()
        with self.assertRaises(F.Refused): F.validate_preview(q, self.graph)
        q = copy.deepcopy(self.preview); q["stages"][1]["id"] = "syntax"
        with self.assertRaises(F.Refused): F.validate_preview(q, self.graph)

    def test_no_observation_pending(self):
        self.assertEqual(F.status(self.plan_path, self.plan_sha)["status"], "pending-operator-execution")

    def test_pending_expired_does_not_offer_command(self):
        self.plan["queue_expires_utc"] = "2000-01-01T00:00:00Z"
        self.plan.pop("plan_sha256")
        self.plan["plan_sha256"] = F.sha(F.canonical(self.plan))
        digest = self.write(self.plan_path, self.plan)
        report = F.status(self.plan_path, digest)
        self.assertEqual(report["status"], "blocked-expired")
        self.assertIsNone(report["next_operator_command"])
    def test_existing_unknown_state_blocks_repeated_handoff(self):
        (self.state / "queue.running").write_text("fixture lease")
        for _ in range(2):
            report = F.status(self.plan_path, self.plan_sha)
            self.assertEqual(report["status"], "blocked-unreconciled-state")
            self.assertIsNone(report["next_operator_command"])
        self.assertEqual((self.state / "queue.running").read_text(), "fixture lease")

    def test_synthetic_pass_never_live_pass(self):
        result = self.inspect(self.observation())
        self.assertEqual(result["status"], "synthetic-passed")
        self.assertTrue(result["receipt_bytes_verified"])
        self.assertFalse(result["execution_authenticity_verified"])

    def test_fail_blocks_dependency(self):
        result = self.inspect(self.observation(("failed", "not_run"), "failed", 1))
        self.assertEqual(result["status"], "synthetic-failed")
        self.assertEqual(result["stages"][1]["status"], "not_run")

    def test_wrong_dependency_pass_refused(self):
        with self.assertRaises(F.Refused): self.inspect(self.observation(("failed", "passed"), "failed", 1))

    def test_exit_mismatch_refused(self):
        with self.assertRaises(F.Refused): self.inspect(self.observation(code=1))

    def test_owner_and_command_mismatch(self):
        review = self.observation(); review["owner"] = "other-owner"
        with self.assertRaises(F.Refused): self.inspect(review)
        review = self.observation(); review["command"] = ["another-command"]
        with self.assertRaises(F.Refused): self.inspect(review)

    def test_tampered_review_and_stdout(self):
        review = self.observation(); self.write(self.review_path, review)
        with self.assertRaises(F.Refused): F.status(self.plan_path, self.plan_sha, self.review_path, "d" * 64)
        self.stdout_path.write_text("different")
        with self.assertRaises(F.Refused): self.inspect(review)

    def test_receipt_missing_hash_or_tamper(self):
        review = self.observation(); review["receipt_sha256"] = "d" * 64
        with self.assertRaises(F.Refused): self.inspect(review)
        review = self.observation(); self.receipt.write_text("{}")
        with self.assertRaises(F.Refused): self.inspect(review)
        review = self.observation(); self.receipt.unlink()
        with self.assertRaises(OSError): self.inspect(review)

    def test_live_lease_not_removed(self):
        review = self.observation(); lease = self.state / "queue.running"; lease.write_text("fixture")
        with self.assertRaises(F.Refused): self.inspect(review)
        self.assertTrue(lease.exists())

    def test_unknown_fields_and_duplicate_keys(self):
        with self.assertRaises(F.Refused): F.decode(b'{"a":1,"a":2}')
        review = self.observation(); review["extra"] = True
        with self.assertRaises(F.Refused): self.inspect(review)

    def test_pending_outer_abort_does_not_promote(self):
        review = self.observation(); self.receipt.unlink(); review["receipt_sha256"] = None
        review["original_exit"] = 3
        self.assertEqual(self.inspect(review)["status"], "blocked-operator-approval")

    def test_definition_requires_independent_hash_before_any_invocation(self):
        manifest = self.root / "manifest.json"
        raw = F.canonical({"schema": "must-not-be-parsed-without-review"})
        manifest.write_bytes(raw)
        calls = []
        def forbidden(*args):
            calls.append(args)
            raise AssertionError("unreviewed definition caused invocation")
        for pin in (None, "d" * 64):
            with self.assertRaisesRegex(F.Refused, "independently reviewed definition SHA"):
                F.Factory(manifest, pin, invoke=forbidden)
        self.assertEqual(calls, [])
        with self.assertRaisesRegex(F.Refused, "invalid factory definition"):
            F.Factory(manifest, F.sha(raw), invoke=forbidden)
        self.assertEqual(calls, [])

    def test_operator_reconciliation_never_plain_pass(self):
        review = self.observation(); review["classification"] = "operator-reported"
        result = self.inspect(review)
        self.assertEqual(result["status"], "operator-reported-passed")
        self.assertEqual(result["queue_status"], "passed")
        self.assertFalse(result["execution_authenticity_verified"])
        self.assertFalse(result["execution_authorization_verified"])
        review = self.observation(("failed", "not_run"), "failed", 1); review["classification"] = "operator-reported"
        result = self.inspect(review)
        self.assertEqual(result["status"], "operator-reported-failed")
        self.assertEqual(result["queue_status"], "failed")

    def test_config_external_execution_and_includes_refused(self):
        F.reviewed_git_config(b"core.repositoryformatversion\0core.filemode\0user.name\0")
        for key in (b"filter.demo.clean", b"core.hooksPath", b"core.fsmonitor", b"include.path",
                    b"includeIf.gitdir:example.path", b"diff.external", b"diff.demo.textconv", b"merge.demo.driver"):
            with self.assertRaisesRegex(F.Refused, "configured Git extension"):
                F.reviewed_git_config(key + b"\0")
        with self.assertRaises(F.Refused): F.reviewed_git_config(b"missing-nul")
    def test_no_queue_in_broker_allowlist(self):
        f = object.__new__(F.Factory)
        with self.assertRaises(F.Refused): f.broker("queue", "--execute")
        with self.assertRaises(F.Refused): f.broker("--apply", "queue")


if __name__ == "__main__":
    unittest.main()
