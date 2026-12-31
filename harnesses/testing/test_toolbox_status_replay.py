import importlib.util
import json
import os
import tempfile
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


class FiniteTransitionMatrix(unittest.TestCase):
    """Bounded documented single-edge conformance, not a general state proof."""
    # Independent contract rows from docs/TOOLBOX-STATUS-REPLAY.md, not the
    # implementation TRANSITIONS map. Every state has one actual replay witness.
    STATES = ("queued", "running", "blocked", "cancelled", "stale", "verified")
    TAIL = {"queued": (), "running": ("start",), "blocked": ("start", "block"),
            "cancelled": ("cancel",), "stale": ("stale",), "verified": ("start", "verify")}
    EDGES = {
        "queue": (None, None, None, None, None, None),
        "start": ("running", None, None, None, None, None),
        "block": (None, "blocked", None, None, None, None),
        "cancel": ("cancelled", "cancelled", "cancelled", None, None, None),
        "stale": ("stale", "stale", "stale", None, None, "stale"),
        "restart": (None, None, "queued", "queued", "queued", "queued"),
        "verify": (None, "verified", None, None, None, None),
    }

    def witness(self, state, pending=False):
        events = [event(1, "queue")]
        if pending:
            events.append(event(2, "request", decision_id="first", proposal_sha256=P))
        for kind in self.TAIL[state]:
            payload = {"evidence_sha256": V} if kind == "verify" else {}
            events.append(event(len(events)+1, kind, **payload))
        return events

    def checked(self, events, expected=A):
        return replay.replay(doc(*events), expected, {V, E})

    def test_documented_lifecycle_one_step_matrix(self):
        tested = 0
        for kind, targets in self.EDGES.items():
            self.assertEqual(len(targets), len(self.STATES))
            for state, target in zip(self.STATES, targets, strict=True):
                with self.subTest(state=state, event=kind, expected=target):
                    prefix = self.witness(state)
                    original = self.checked(prefix)
                    self.assertEqual(original["state"], state)
                    self.assertEqual(original["authority"], "none")
                    next_attempt = 2 if kind == "restart" else 1
                    ctx = B if kind == "restart" else A
                    payload = {"evidence_sha256": E} if kind == "verify" else {}
                    candidate = prefix + [event(len(prefix)+1, kind, next_attempt, ctx, **payload)]
                    if target is None:
                        # Well-formed sequence/context/evidence; the transition itself must be refused.
                        reason = "invalid_restart" if kind in {"queue", "restart"} else "invalid_transition"
                        with self.assertRaisesRegex(ValueError, "^" + reason + "$"):
                            self.checked(candidate, ctx)
                    else:
                        actual = self.checked(candidate, ctx)
                        self.assertEqual((actual["state"], actual["attempt"], actual["authority"]),
                                         (target, next_attempt, "none"))
                        self.assertTrue(actual["context_matches"])
                        self.assertEqual(actual["verification_sha256"], E if target == "verified" else None)
                    tested += 1
        self.assertEqual(tested, 42)

    def test_documented_decision_activity_matrix(self):
        tested = 0
        for state in self.STATES:
            for kind in ("request", "approve", "reject"):
                with self.subTest(state=state, event=kind):
                    # A valid old request exists even when cancel/stale has invalidated it.
                    prefix = self.witness(state, pending=True)
                    original = self.checked(prefix)
                    self.assertEqual(original["state"], state)
                    payload = {"decision_id": "second" if kind == "request" else "first", "proposal_sha256": P}
                    if kind != "request":
                        payload["evidence_sha256"] = E
                    candidate = prefix + [event(len(prefix)+1, kind, **payload)]
                    if state in ("queued", "running", "blocked"):
                        actual = self.checked(candidate)
                        expected_decision = {"request": "pending", "approve": "approved", "reject": "rejected"}[kind]
                        self.assertEqual(actual["decisions"][payload["decision_id"]]["status"], expected_decision)
                        self.assertEqual((actual["state"], actual["authority"]), (state, "none"))
                        self.assertEqual(actual["verification_sha256"], original["verification_sha256"])
                    else:
                        with self.assertRaisesRegex(ValueError, "^inactive_decision$"):
                            self.checked(candidate)
                    tested += 1
        self.assertEqual(tested, 18)

    def test_v2_verification_at_each_declared_prefix(self):
        # Two abstract milestones, all three prefix lengths. No native claims.
        required = ("first", "second")
        pins = ("2"*64, "3"*64)
        observations = [event(i+3, "observe", milestone_id=name, evidence_sha256=pin)
                        for i,(name,pin) in enumerate(zip(required,pins,strict=True))]
        for n in range(len(required)+1):
            with self.subTest(prefix=n):
                prefix = [event(1,"queue"),event(2,"start")] + observations[:n]
                reviewed = tuple(f"1:{name}:{pin}" for name,pin in zip(required[:n], pins[:n], strict=True))
                def checked(events):
                    return replay.replay({"schema":"local-status/v2","events":events}, A, {V}, required, reviewed)
                view = checked(prefix)
                self.assertEqual(view["observed_milestones"],list(required[:n]))
                self.assertIsNone(view["verification_sha256"])
                candidate = prefix + [event(len(prefix)+1,"verify",evidence_sha256=V)]
                if n < len(required):
                    with self.assertRaisesRegex(ValueError,"^required_milestones_incomplete$"):
                        checked(candidate)
                else:
                    actual = checked(candidate)
                    self.assertEqual((actual["state"],actual["verification_sha256"],actual["authority"]),("verified",V,"none"))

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

    def test_local_absolute_ledger_and_lexical_refusals(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "ledger.json"
            target.write_bytes(b"{}")
            self.assertEqual(replay.read_ledger(target), b"{}")
            with self.assertRaisesRegex(ValueError, "invalid_local_path"):
                replay.read_ledger(Path("relative.json"))
            with self.assertRaisesRegex(ValueError, "invalid_local_path"):
                replay.read_ledger(root / ".." / "ledger.json")
            with self.assertRaisesRegex(ValueError, "invalid_file"):
                replay.read_ledger(root)
            if os.name == "nt":
                for path in (r"\\invalid-fixture-host\share\ledger.json",
                             r"\\?\C:\ledger.json", str(target) + ":alternate",
                             str(root / "CON.json")):
                    with self.subTest(path=path), self.assertRaisesRegex(ValueError, "invalid_local_path"):
                        replay.read_ledger(Path(path))

    def test_link_leaf_and_link_ancestor_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            real = root / "real"
            real.mkdir()
            target = real / "ledger.json"
            target.write_bytes(b"{}")
            leaf, ancestor = root / "leaf.json", root / "ancestor"
            try:
                leaf.symlink_to(target)
                ancestor.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation unavailable: {type(exc).__name__}")
            with self.assertRaisesRegex(ValueError, "invalid_file"):
                replay.read_ledger(leaf)
            with self.assertRaisesRegex(ValueError, "invalid_ancestor"):
                replay.read_ledger(ancestor / "ledger.json")

    @unittest.skipUnless(os.name == "nt", "Windows junction fixture")
    def test_windows_junction_ancestor_refused(self):
        import _winapi
        if not hasattr(_winapi, "CreateJunction"):
            self.skipTest("Python runtime has no junction fixture helper")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            real = root / "real"
            real.mkdir()
            (real / "ledger.json").write_bytes(b"{}")
            junction = root / "junction"
            try:
                _winapi.CreateJunction(str(real), str(junction))
            except OSError as exc:
                self.skipTest(f"junction creation unavailable: {type(exc).__name__}")
            try:
                with self.assertRaisesRegex(ValueError, "invalid_ancestor"):
                    replay.read_ledger(junction / "ledger.json")
            finally:
                junction.rmdir()

    @unittest.skipUnless(os.name == "nt", "Windows drive type mock")
    def test_mapped_remote_drive_refused_before_path_reads(self):
        import ctypes
        from unittest import mock
        with mock.patch.object(ctypes.windll.kernel32, "GetDriveTypeW", return_value=4) as drive:
            with mock.patch.object(Path, "lstat", side_effect=AssertionError("must not read remote")):
                with self.assertRaisesRegex(ValueError, "invalid_local_path"):
                    replay.read_ledger(Path(r"Z:\fixture\ledger.json"))
            drive.assert_called_once_with("Z:\\")

    def test_descriptor_size_and_mutation_refused(self):
        from types import SimpleNamespace
        from unittest import mock
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "ledger.json"
            target.write_bytes(b"{}")
            info = target.stat()
            def snapshot(**changes):
                fields = {key: getattr(info, key, 0) for key in
                          ("st_mode", "st_dev", "st_ino", "st_size", "st_mtime_ns", "st_file_attributes")}
                return SimpleNamespace(**(fields | changes))
            with mock.patch.object(replay.os, "fstat", return_value=snapshot(st_size=replay.MAX_BYTES+1)):
                with self.assertRaisesRegex(ValueError, "ledger_limit"):
                    replay.read_ledger(target)
            with mock.patch.object(replay.os, "fstat", side_effect=[snapshot(), snapshot(st_mtime_ns=info.st_mtime_ns+1)]):
                with self.assertRaisesRegex(ValueError, "ledger_changed"):
                    replay.read_ledger(target)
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



MILESTONES = ("hosted-ci", "hosted-stage", "installer-exit", "first-window",
              "editor-ready", "clean-close")
MILESTONE_HASHES = tuple(str(i)*64 for i in range(2, 8))


def release_events(attempt=1, ctx=A, offset=0):
    start = [event(offset + 1, "queue" if attempt == 1 else "restart", attempt, ctx),
             event(offset + 2, "start", attempt, ctx)]
    observed = [event(offset + i + 3, "observe", attempt, ctx, milestone_id=name,
                      evidence_sha256=sha) for i, (name, sha) in
                enumerate(zip(MILESTONES, MILESTONE_HASHES))]
    return start + observed


class ReleaseMilestoneTests(unittest.TestCase):
    def setUp(self):
        self.events = release_events()

    @staticmethod
    def pins(events):
        return [f"{e['attempt']}:{e['milestone_id']}:{e['evidence_sha256']}"
                for e in events if e["kind"] == "observe"]

    def check(self, events, expected=A, pins=None, required=MILESTONES):
        return replay.replay({"schema": "local-status/v2", "events": events}, expected,
                             {V}, required, self.pins(events) if pins is None else pins)

    def test_exact_six_observations_and_separate_verification(self):
        partial = self.check(self.events)
        self.assertTrue(partial["milestones_complete"])
        self.assertEqual(partial["state"], "running")
        self.assertIsNone(partial["verification_sha256"])
        complete = self.check(self.events + [event(9, "verify", evidence_sha256=V)])
        self.assertEqual(complete["state"], "verified")
        self.assertEqual(complete["observed_milestones"], list(MILESTONES))
        self.assertEqual(complete["authority"], "none")
        self.assertEqual(complete["classification"], "reviewed-reported-evidence")

    def test_earlier_commit_success_is_not_current_candidate(self):
        verified = self.events + [event(9, "verify", evidence_sha256=V)]
        successor = {**A, "source_revision": "0"*40}
        stale = self.check(verified, expected=successor)
        self.assertEqual(stale["state"], "stale")
        self.assertFalse(stale["milestones_complete"])
        self.assertEqual(stale["observed_milestones"], [])
        self.assertIsNone(stale["verification_sha256"])
        with self.assertRaisesRegex(ValueError, "foreign_or_stale_context"):
            self.check(self.events[:2] + [{**self.events[2], **successor}])

    def test_hosted_only_and_never_ready_cannot_verify(self):
        for n in (4, 5, 6):  # hosted only, installer exit, first window
            prefix = self.events[:n]
            with self.subTest(n=n):
                state = self.check(prefix)
                self.assertFalse(state["milestones_complete"])
                self.assertIsNone(state["verification_sha256"])
                with self.assertRaisesRegex(ValueError, "required_milestones_incomplete"):
                    self.check(prefix + [event(n+1, "verify", evidence_sha256=V)])
        never = self.check(self.events[:6] + [event(7, "block")])
        self.assertEqual(never["state"], "blocked")
        self.assertEqual(never["observed_milestones"], list(MILESTONES[:4]))
        self.assertFalse(never["milestones_complete"])

    def test_early_close_and_duplicate_observation_refused(self):
        prefix = self.events[:6]  # first window
        early_close = {**self.events[7], "seq": 7}
        with self.assertRaisesRegex(ValueError, "unexpected_milestone"):
            self.check(prefix + [early_close])
        duplicate = {**self.events[5], "seq": 7}
        with self.assertRaises(ValueError):
            self.check(prefix + [duplicate], pins=self.pins(prefix))

    def test_observation_pins_are_independent_and_scoped(self):
        pins = self.pins(self.events)
        for altered in (pins[:-1], pins[:-1] + ["2:clean-close:" + MILESTONE_HASHES[-1]],
                        pins[:-1] + ["1:clean-close:" + "0"*64]):
            with self.subTest(altered=altered), self.assertRaisesRegex(
                    ValueError, "missing_or_wrong_milestone_pin"):
                self.check(self.events, pins=altered)
        with self.assertRaisesRegex(ValueError, "duplicate_milestone_pin"):
            self.check(self.events, pins=pins+[pins[0]])
        with self.assertRaisesRegex(ValueError, "duplicate_milestone_evidence"):
            self.check(self.events, pins=pins[:-1]+["1:clean-close:"+MILESTONE_HASHES[0]])
        with self.assertRaisesRegex(ValueError, "duplicate_evidence_pin"):
            self.check(self.events, pins=pins[:-1]+["1:clean-close:"+V])
        with self.assertRaisesRegex(ValueError, "unused_milestone_pin"):
            self.check(self.events[:4], pins=pins)
        swapped = {**self.events[6], "evidence_sha256": MILESTONE_HASHES[3]}
        with self.assertRaisesRegex(ValueError, "missing_or_wrong_milestone_pin"):
            self.check(self.events[:6]+[swapped], pins=pins)

    def test_restart_does_not_carry_observations_or_allow_old_evidence(self):
        tail = self.events[:6] + [event(7, "block"), event(8, "restart", 2, B),
                                 event(9, "start", 2, B)]
        result = self.check(tail, expected=B)
        self.assertEqual(result["observed_milestones"], [])
        self.assertFalse(result["milestones_complete"])
        bad = event(10, "observe", 2, B, milestone_id=MILESTONES[0],
                    evidence_sha256=MILESTONE_HASHES[0])
        with self.assertRaisesRegex(ValueError, "missing_or_wrong_milestone_pin"):
            self.check(tail+[bad], expected=B, pins=self.pins(tail))
        with self.assertRaisesRegex(ValueError, "duplicate_milestone_evidence"):
            self.check(tail+[bad], expected=B)
        fresh = [event(10+i,"observe",2,B,milestone_id=name,
                       evidence_sha256=chr(ord("a")+i)*64)
                 for i, name in enumerate(MILESTONES)]
        result = self.check(tail+fresh+[event(16,"verify",2,B,evidence_sha256=V)],
                            expected=B)
        self.assertEqual(result["state"], "verified")
        self.assertEqual(result["attempt"], 2)
        self.assertTrue(result["milestones_complete"])

    def test_v1_and_v2_modes_are_explicit(self):
        minimal = self.events[:2]
        for required in ((), ("same", "same"), ("bad name",), tuple("x"+str(i) for i in range(33))):
            with self.subTest(required=required), self.assertRaisesRegex(
                    ValueError, "invalid_milestone_policy"):
                self.check(minimal, required=required)
        with self.assertRaisesRegex(ValueError, "invalid_milestone_policy"):
            replay.replay(doc(*minimal), A, {V}, MILESTONES)
        with self.assertRaisesRegex(ValueError, "invalid_event_fields"):
            replay.replay(doc(*self.events[:3]), A, {V})

    def test_cli_release_success_and_incomplete_failure(self):
        fixture = ROOT / "fixtures/testing/toolbox-status-replay/release-milestones.json"
        raw = fixture.read_bytes()
        verified = json.loads(raw)["events"]
        self.assertEqual(verified, self.events + [event(9, "verify", evidence_sha256=V)])
        with tempfile.TemporaryDirectory() as folder:
            current = Path(folder) / "ledger.json"
            for evs, expected_code in ((verified, 0), (verified[:4], 1),
                                       (verified[:6]+[event(7, "block")], 1),
                                       (verified[:6]+[{**verified[7], "seq": 7}], 2)):
                current.write_bytes(json.dumps({"schema":"local-status/v2","events":evs}).encode("utf-8"))
                digest = hashlib.sha256(current.read_bytes()).hexdigest()
                command = [sys.executable,"-I","-B",str(SCRIPT),str(current),
                           "--reviewed-ledger-sha256",digest,
                           "--expected-checkout-sha256",A["checkout_sha256"],
                           "--expected-source-revision",A["source_revision"],
                           "--expected-plan-sha256",A["plan_sha256"],
                           "--reviewed-evidence-sha256",V]
                for name in MILESTONES:
                    command.extend(("--required-milestone",name))
                for pin in self.pins(evs):
                    command.extend(("--reviewed-milestone",pin))
                with self.subTest(expected_code=expected_code):
                    actual = subprocess.run(command, capture_output=True, text=True, timeout=15)
                    self.assertEqual(actual.returncode, expected_code, actual.stdout+actual.stderr)
                    report = json.loads(actual.stdout)
                    self.assertEqual(report["authority"], "none")
                    if expected_code == 1:
                        self.assertFalse(report["milestones_complete"])


if __name__ == "__main__":
    unittest.main()
