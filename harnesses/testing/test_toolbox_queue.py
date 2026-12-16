import importlib.util
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

TOOL = Path(__file__).resolve().parents[2] / "tools/testing/toolbox-queue.py"


class Queue(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        base = Path(box.name).resolve()
        self.root = base / "project"
        self.state = base / "state"
        self.cache = base / "cache"
        for directory in (self.root, self.state, self.cache):
            directory.mkdir()
        self.queue = base / "graph.json"
        self.source = self.root / "sample.py"
        self.source.write_text("answer = 42\n")
        self.manifest("syntax.json", "python-parse", {"file": "sample.py"})
        self.manifest("text.json", "text-check",
                      {"file": "sample.py", "kind": "once", "text": "answer = 42"})
        self.graph = [
            {"id": "check-print", "manifest": "text.json", "needs": ["syntax"], "estimate_seconds": 2},
            {"id": "syntax", "manifest": "syntax.json", "needs": [], "estimate_seconds": 1}]
        self.save_graph()

    def manifest(self, name, kind, options):
        (self.root / name).write_text(json.dumps({"schema": 1, "allow": ["sample.py"],
            "jobs": [{"id": "check", "kind": kind, "options": options}]}), encoding="utf-8")

    def save_graph(self, offset=10):
        expiry = (datetime.now(timezone.utc) + timedelta(minutes=offset)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.queue.write_text(json.dumps({"schema": 1, "expires_utc": expiry, "stages": self.graph}))

    def call(self, *args):
        p = subprocess.run([sys.executable, "-B", str(TOOL), str(self.queue), "--root", str(self.root),
                            "--state-dir", str(self.state), "--cache-dir", str(self.cache), *args],
                           capture_output=True, timeout=20)
        return p.returncode, json.loads(p.stdout)

    def approve(self):
        code, plan = self.call()
        self.assertEqual((code, plan["status"]), (0, "planned"))
        self.assertEqual([x["id"] for x in plan["stages"]], ["syntax", "check-print"])
        self.assertEqual(plan["estimated_seconds"], 3)
        return "--execute", "--approve-sha256", plan["plan_sha256"]

    def test_dependency_order_cache_receipt_and_no_write(self):
        original = self.source.read_bytes()
        approved = self.approve()
        self.assertFalse(list(self.state.iterdir()))
        rc, result = self.call(*approved)
        self.assertEqual((rc, result["status"]), (0, "passed"))
        self.assertEqual([x["status"] for x in result["stages"]], ["passed", "passed"])
        self.assertEqual(self.call(*approved)[1]["stages"][0]["cached_checks"], 1)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(len(list(self.state.glob("queue-*.json"))), 2)
        self.assertFalse((self.state / "queue.running").exists())

    def test_review_lists_only_validated_types_and_relative_files(self):
        marker = "SYNTHETIC_OPTION_NOT_FOR_OUTPUT"
        self.manifest("text.json", "text-check",
                      {"file": "sample.py", "kind": "absent", "text": marker})
        original = self.source.read_bytes(), self.source.stat().st_mtime_ns
        self.assertNotIn(marker, self.source.read_text())
        rc, plain = self.call()
        self.assertEqual(rc, 0)
        rc, review = self.call("--show-checks")
        self.assertEqual(rc, 0)
        self.assertEqual(plain["schema"], 1)
        self.assertTrue(all(set(row) == {"id", "needs", "worker_plan", "estimate_seconds"}
                            for row in plain["stages"]))
        self.assertEqual([row.pop("checks") for row in review["stages"]], [
            [{"kind": "python-parse", "file": "sample.py"}],
            [{"kind": "text-check", "file": "sample.py"}],
        ])
        self.assertEqual(review, plain)
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertEqual(list(self.cache.iterdir()), [])
        self.assertEqual(self.call("--show-checks", "--approve-sha256", review["plan_sha256"])[0], 2)
        self.assertEqual(self.call("--inspect-lease", "--show-checks")[0], 2)
        execute = ("--execute", "--approve-sha256", review["plan_sha256"])
        self.assertEqual(self.call(*execute, "--show-checks")[0], 2)
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertEqual(list(self.cache.iterdir()), [])
        rc, result = self.call(*execute)
        self.assertEqual((rc, result["status"], result["plan_sha256"]),
                         (0, "passed", review["plan_sha256"]))
        self.assertEqual((self.source.read_bytes(), self.source.stat().st_mtime_ns), original)
        self.assertTrue(all("checks" not in row for row in result["stages"]))

    def test_review_approval_refuses_source_or_manifest_change_before_writes(self):
        rc, review = self.call("--show-checks")
        self.assertEqual(rc, 0)
        approval = ("--execute", "--approve-sha256", review["plan_sha256"])
        original = self.source.read_bytes()
        self.source.write_text("answer = 43\n")
        self.assertEqual(self.call(*approval)[0], 2)
        self.source.write_bytes(original)
        # Identical displayed checks, different literal text in the approval.
        self.manifest("text.json", "text-check",
                      {"file": "sample.py", "kind": "once", "text": "answer"})
        rc, changed = self.call("--show-checks")
        self.assertEqual(rc, 0)
        self.assertEqual([row["checks"] for row in review["stages"]],
                         [row["checks"] for row in changed["stages"]])
        self.assertNotEqual(review["plan_sha256"], changed["plan_sha256"])
        self.assertEqual(self.call(*approval)[0], 2)
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_review_refuses_linked_or_missing_inputs_without_paths(self):
        alias = self.root / "linked.py"
        os.link(self.source, alias)
        def assert_refused():
            rc, result = self.call("--show-checks")
            self.assertEqual((rc, result["status"]), (2, "refused"))
            self.assertEqual(result["error"], "could not validate queue preview inputs")
            self.assertNotIn("stages", result)

        assert_refused()
        alias.unlink()
        self.source.rename(self.root / "replacement.txt")
        assert_refused()
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_review_does_not_use_the_initial_manifest_read(self):
        # Change one manifest after its preliminary count check. The display
        # must describe the same later request that W.prepare hashes.
        spec = importlib.util.spec_from_file_location("queue_preview_fixture", TOOL)
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", [str(TOOL.parent), *sys.path]):
            spec.loader.exec_module(module)
        args = SimpleNamespace(root=self.root, state_dir=self.state, cache_dir=self.cache,
                               manifest=self.queue, show_checks=True)
        load_request = module.W.load_request
        changed = False

        def replace_after_read(path):
            nonlocal changed
            req = load_request(path)
            if path.name == "text.json" and not changed:
                self.manifest("text.json", "python-parse", {"file": "sample.py"})
                changed = True
            return req

        with patch.object(module.W, "load_request", side_effect=replace_after_read):
            plan, *_ = module.prepare(args)
        self.assertTrue(changed)
        self.assertEqual(plan["stages"][1]["checks"], [{"kind": "python-parse", "file": "sample.py"}])
        self.assertEqual(self.call("--show-checks"), (0, plan))
        self.assertEqual(list(self.state.iterdir()), [])
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_failed_stage_stops_dependent_and_leaves_files(self):
        self.source.write_text("answer =\n")
        original = self.source.read_bytes()
        rc, result = self.call(*self.approve())
        self.assertEqual((rc, result["status"]), (1, "failed"))
        self.assertEqual([x["status"] for x in result["stages"]], ["failed", "not_run"])
        self.assertEqual(self.source.read_bytes(), original)

    def test_new_input_and_existing_lease_refuse(self):
        old = self.approve()
        self.source.write_text("answer = 41\n")
        self.assertEqual(self.call(*old)[0], 2)
        fresh = self.approve()
        (self.state / "queue.running").write_text("another owner")
        self.assertEqual(self.call(*fresh)[0], 2)
        self.assertFalse(list(self.state.glob("queue-*.json")))

    def inspect(self):
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--inspect-lease",
                            "--state-dir", str(self.state)], capture_output=True, timeout=10)
        self.assertEqual(p.returncode, 0, p.stderr)
        result = json.loads(p.stdout)
        self.assertFalse(result["lease_modified"])
        return result

    def test_inspect_absent_legacy_invalid_and_no_execution(self):
        lease = self.state / "queue.running"
        self.assertEqual(self.inspect()["status"], "not_observed")
        for contents, reason in (("queue-" + "a"*32 + ".json\n", "legacy"),
                                 ("{broken\n", "could not be read")):
            lease.write_text(contents, encoding="ascii")
            before = lease.read_bytes(), lease.stat().st_mtime_ns
            result = self.inspect()
            self.assertEqual(result["owner"], "unknown")
            self.assertIn(reason, result["reason"])
            self.assertEqual((lease.read_bytes(), lease.stat().st_mtime_ns), before)
        self.assertEqual(self.call("--inspect-lease", "--execute")[0], 2)
        self.assertEqual(list(self.state.iterdir()), [lease])

    @unittest.skipUnless(sys.platform == "win32", "native Windows process identity")
    def test_native_running_pid_and_different_start_identity(self):
        code = ("import importlib.util,sys;sys.path.insert(0,sys.argv[2]);"
                "s=importlib.util.spec_from_file_location('queue_tool',sys.argv[1]);"
                "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
                "print(m.windows_process(int(sys.argv[3]))[1])")
        pid = os.getpid()
        stamp = int(subprocess.check_output([sys.executable, "-B", "-c", code,
                                             str(TOOL), str(TOOL.parent), str(pid)], timeout=10))
        lease = self.state / "queue.running"
        for start, expected in ((stamp, "matching_local_process_observed"),
                                (stamp + 1, "not_observed")):
            lease.write_text(json.dumps({"schema": 2, "receipt": "queue-"+"a"*32+".json",
                                         "pid": pid, "windows_start": start}))
            before = lease.read_bytes(), lease.stat().st_mtime_ns
            self.assertEqual(self.inspect()["owner"], expected)
            self.assertEqual((lease.read_bytes(), lease.stat().st_mtime_ns), before)

    def test_interrupted_owner_preserves_evidence_and_requires_fresh_review(self):
        approved = self.approve()
        marker = self.state.parent / "before-second-stage"
        lease = self.state / "queue.running"
        original = self.source.read_bytes(), self.source.stat().st_mtime_ns
        # Pause only at the boundary between two real read-only checks. Exit
        # the fixture without finally blocks, not by crashing the host or Python.
        fixture = """
import importlib.util
import os
from pathlib import Path
import sys

tool, marker, *args = sys.argv[1:]
sys.path.insert(0, str(Path(tool).parent))
spec = importlib.util.spec_from_file_location("queue_restart_fixture", tool)
queue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(queue)
run = queue.W.main

def pause_before_second_stage(params):
    if Path(params[0]).name == "text.json":
        Path(marker).touch(exist_ok=False)
        os._exit(73 if sys.stdin.buffer.read(1) == b"x" else 74)
    return run(params)

queue.W.main = pause_before_second_stage
sys.argv = [tool, *args]
sys.exit(queue.main())
"""
        with subprocess.Popen(
            [sys.executable, "-B", "-c", fixture, str(TOOL), str(marker), str(self.queue),
             "--root", str(self.root), "--state-dir", str(self.state),
             "--cache-dir", str(self.cache), *approved],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ) as child:
            try:
                deadline = time.monotonic() + 10
                while not marker.exists() and child.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.025)
                self.assertTrue(marker.exists(), "fixture did not reach the interruption boundary")
                prior = lease.read_bytes(), lease.stat().st_mtime_ns
                record = json.loads(prior[0])
                self.assertEqual(record["pid"], child.pid)
                live = "matching_local_process_observed" if sys.platform == "win32" else "unknown"
                self.assertEqual(self.inspect()["owner"], live)
                rc, blocked = self.call(*approved)
                self.assertEqual((rc, blocked["status"]), (2, "refused"))
                self.assertIn("busy or needs review", blocked["error"])
                self.assertEqual((lease.read_bytes(), lease.stat().st_mtime_ns), prior)
                _, stderr = child.communicate(input=b"x", timeout=10)
                self.assertEqual(child.returncode, 73, stderr)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate(timeout=10)

        stopped = "not_observed" if sys.platform == "win32" else "unknown"
        self.assertEqual(self.inspect()["owner"], stopped)
        rc, blocked = self.call(*approved)
        self.assertEqual((rc, blocked["status"]), (2, "refused"))
        self.assertIn("busy or needs review", blocked["error"])
        self.assertEqual(list(self.state.iterdir()), [lease])
        self.assertEqual((lease.read_bytes(), lease.stat().st_mtime_ns), prior)

        # Use a new state only after the test has reaped its own child.
        # The old approval cannot authorize this new state directory.
        old_state = self.state
        self.state = old_state.with_name("new-state")
        self.state.mkdir()
        self.assertEqual(self.call(*approved)[0], 2)
        self.assertEqual(list(self.state.iterdir()), [])
        renewed = self.approve()
        self.assertNotEqual(renewed, approved)
        rc, result = self.call(*renewed)
        self.assertEqual((rc, result["status"]), (0, "passed"))
        self.assertEqual([row["cached_checks"] for row in result["stages"]], [1, 0])
        receipt = self.state / result["receipt"]
        self.assertEqual(json.loads(receipt.read_bytes()), {k: v for k, v in result.items()
                                                            if k != "receipt"})
        self.assertEqual(list(self.state.iterdir()), [receipt])
        self.assertEqual((self.source.read_bytes(), self.source.stat().st_mtime_ns), original)
        receipt_before = receipt.read_bytes(), receipt.stat().st_mtime_ns
        self.source.write_text("answer = 41\n")
        rc, stale = self.call(*renewed)
        self.assertEqual((rc, stale["status"]), (2, "refused"))
        self.assertIn("approved queue plan does not match", stale["error"])
        self.assertEqual(list(self.state.iterdir()), [receipt])
        self.assertEqual((receipt.read_bytes(), receipt.stat().st_mtime_ns), receipt_before)
        self.assertEqual(list(old_state.iterdir()), [lease])
        self.assertEqual((lease.read_bytes(), lease.stat().st_mtime_ns), prior)


    def test_cycle_expiry_and_proposal_refuse(self):
        self.graph[1]["needs"] = ["check-print"]
        self.save_graph()
        self.assertEqual(self.call()[0], 2)
        self.graph[1]["needs"] = []
        self.save_graph(-1)
        self.assertEqual(self.call()[0], 2)
        self.save_graph()
        self.manifest("syntax.json", "text-proposal", {"file": "sample.py", "old": "42", "new": "41"})
        self.assertEqual(self.call()[0], 2)


if __name__ == "__main__":
    unittest.main()
