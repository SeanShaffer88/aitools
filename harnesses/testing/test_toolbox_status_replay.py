import importlib.util
import json
from pathlib import Path
import unittest
import hashlib
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/testing/toolbox-status-replay.py"
spec = importlib.util.spec_from_file_location("status_replay", SCRIPT)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)
A = {"checkout_sha256": "a"*64, "source_revision": "b"*40, "plan_sha256": "c"*64}
B = {**A, "plan_sha256": "d"*64}
P = "e"*64
E = "f"*64
V = "1"*64


def event(seq, kind, attempt=1, ctx=A, **payload):
    return {**ctx, "seq": seq, "attempt": attempt, "kind": kind, **payload}


def doc(*events):
    return {"schema": "local-status/v1", "events": list(events)}


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.q = event(1, "queue")
        self.s = event(2, "start")
        self.r = event(3, "request", decision_id="review", proposal_sha256=P)
        self.a = event(4, "approve", decision_id="review",
                       proposal_sha256=P, evidence_sha256=E)
        self.v = event(5, "verify", evidence_sha256=V)

    def check(self, *events, expected=A, pins=(E, V)):
        return replay.replay(doc(*events), expected, set(pins))

    def test_verified_exact_and_approval_distinct(self):
        result = self.check(self.q, self.s, self.r, self.a, self.v)
        self.assertEqual(result["state"], "verified")
        self.assertEqual(result["verification_sha256"], V)
        self.assertEqual(result["decisions"]["review"]["status"], "approved")
        self.assertEqual(result["authority"], "none")

    def test_pending_rejected_and_blocked(self):
        pending = self.check(self.q, self.s, self.r)
        self.assertEqual(pending["decisions"]["review"]["status"], "pending")
        result = self.check(self.q, self.s, self.r, {**self.a, "kind": "reject"},
                            event(5, "block"))
        self.assertEqual(result["state"], "blocked")
        self.assertEqual(result["decisions"]["review"]["status"], "rejected")
        self.assertIsNone(result["verification_sha256"])

    def test_current_context_mismatch_expires_approval(self):
        for field in A:
            changed = {**A, field: "0"*len(A[field])}
            with self.subTest(field=field):
                result = self.check(self.q, self.s, self.r, self.a, self.v,
                                    expected=changed)
                self.assertEqual(result["state"], "stale")
                self.assertEqual(result["decisions"]["review"]["status"], "stale")
                self.assertFalse(result["context_matches"])
                self.assertIsNone(result["verification_sha256"])

    def test_cancel_restart_and_old_pending_refused(self):
        cancellation = event(4, "cancel")
        restart = event(5, "restart", 2, B)
        result = self.check(self.q, self.s, self.r, cancellation, restart, expected=B)
        self.assertEqual(result["state"], "queued")
        self.assertEqual(result["decisions"]["review"]["status"], "stale")
        with self.assertRaisesRegex(ValueError, "stale_or_wrong_decision"):
            self.check(self.q, self.s, self.r, cancellation, restart,
                       event(6, "approve", 2, B, decision_id="review",
                             proposal_sha256=P, evidence_sha256=E), expected=B)

    def test_restart_requires_new_attempt_and_invalidates_approved(self):
        tail = (event(5, "block"), event(6, "restart", 2))
        result = self.check(self.q, self.s, self.r, self.a, *tail)
        self.assertEqual(result["decisions"]["review"]["status"], "stale")
        with self.assertRaisesRegex(ValueError, "invalid_attempt"):
            self.check(self.q, self.s, self.r, self.a, tail[0], {**tail[1], "attempt": 1})

    def test_reject_out_of_order_and_duplicate(self):
        cases = [
            (self.s,),
            (self.q, self.q),
            (self.q, event(2, "verify", evidence_sha256=V)),
            (self.q, self.s, event(3, "restart", 2)),
            (self.q, self.s, self.r, {**self.r, "seq": 4}),
            (self.q, self.s, self.r, self.a, {**self.a, "seq": 5}),
            (self.q, self.s, self.r, self.a, {**self.v, "evidence_sha256": E}),
            (self.q, self.s, self.r, {**self.a, "proposal_sha256": V}),
            (self.q, self.s, self.r, {**self.a, "attempt": 2}),
            (self.q, self.s, self.r, {**self.a, **B}),
            (self.q, self.s, self.r, {**self.a, "kind": []}),
            (self.q, {**self.s, "seq": True}),
            (self.q, {**self.s, "extra": "no"}),
        ]
        for events in cases:
            with self.subTest(events=events), self.assertRaises(ValueError):
                self.check(*events)

    def test_unreviewed_evidence_and_wrong_type(self):
        for pin in (None, [], V, "F"*64):
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                self.check(self.q, self.s, self.r, {**self.a, "evidence_sha256": pin},
                           pins=(E,))
        with self.assertRaisesRegex(ValueError, "missing_reviewed_evidence"):
            self.check(self.q, self.s, self.r, self.a, self.v, pins=(E,))

    def test_explicit_stale_and_restart(self):
        result = self.check(self.q, self.s, self.r, self.a, self.v, event(6, "stale"))
        self.assertEqual(result["state"], "stale")
        self.assertIsNone(result["verification_sha256"])
        self.assertEqual(result["decisions"]["review"]["status"], "stale")

    def test_no_hidden_execution_fields(self):
        with self.assertRaisesRegex(ValueError, "invalid_event_fields"):
            self.check({**self.q, "command": ["anything"]})

    def test_json_strict_and_count_bound(self):
        for raw in (b'{"a":1,"a":2}', b'{"a":NaN}', b'\xff',
                    b'['*(replay.MAX_BYTES+1)):
            with self.subTest(raw_length=len(raw)), self.assertRaises(ValueError):
                replay.load(raw)
        with self.assertRaisesRegex(ValueError, "invalid_event_count"):
            self.check(*([self.q]*(replay.MAX_EVENTS+1)))

    def test_cli_exact_synthetic_and_wrong_ledger_pin(self):
        fixture = ROOT / "fixtures/testing/toolbox-status-replay/example.json"
        digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
        cmd = [sys.executable, "-I", "-B", str(SCRIPT), str(fixture),
               "--reviewed-ledger-sha256", digest, "--expected-checkout-sha256", A["checkout_sha256"],
               "--expected-source-revision", A["source_revision"], "--expected-plan-sha256",
               A["plan_sha256"], "--reviewed-evidence-sha256", E,
               "--reviewed-evidence-sha256", V]
        actual = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        self.assertEqual(actual.returncode, 0, actual.stderr)
        self.assertEqual(json.loads(actual.stdout)["state"], "verified")
        cmd[cmd.index(digest)] = "0"*64
        refused = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(json.loads(refused.stdout)["error"], "ledger_digest_mismatch")


if __name__ == "__main__":
    unittest.main()
