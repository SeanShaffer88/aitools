"""Exercise the opt-in lifecycle mode through the actual qualification CLI."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import example_lifecycle as demo

HERE = Path(__file__).resolve().parent
CLI = HERE / "qualification.py"


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="lifecycle-data-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "data"
        self.ids = demo.create(self.root)
        self.index = self.get("lifecycle-observations.json")
        self.policy = self.get("lifecycle-policy.json")

    def get(self, name):
        return json.loads((self.root / name).read_bytes())

    def write_index(self):
        self.ids["index"] = demo.put(self.root, "lifecycle-observations.json", demo.raw_json(self.index))

    def write_policy(self):
        self.ids["policy"] = demo.put(self.root, "lifecycle-policy.json", demo.raw_json(self.policy))

    def stage(self, name):
        row = next(row for row in self.index["receipts"] if row["stage"] == name)
        return row, self.get(row["receipt"]["name"])

    def mutate(self, stage, update):
        row, value = self.stage(stage)
        update(value)
        row["receipt"] = demo.put(self.root, row["receipt"]["name"], demo.raw_json(value))
        self.write_index()

    def invoke(self, code=0, extra=(), args=None):
        argv = demo.args_for(self.root, self.ids) if args is None else args
        proc = subprocess.run([sys.executable, "-I", "-B", str(CLI), *argv, *extra], capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(len(proc.stdout.splitlines()), 1)
        self.assertNotIn(str(self.root).encode(), proc.stdout)
        value = json.loads(proc.stdout)
        self.assertEqual(value["ok"], code == 0)
        self.assertEqual(value["counts"]["findings"], len(value["findings"]))
        self.assertEqual(value["counts"]["stages"], len(value["stages"]))
        return value, proc.stdout

    def finding(self, expected, code=1):
        value, _ = self.invoke(code)
        self.assertIn(expected, {row["code"] for row in value["findings"]}, value)
        return value

    def snapshot(self):
        return {p.name: demo.sha(p.read_bytes()) for p in self.root.iterdir() if p.is_file()}

    def test_complete_synthetic_packet_repeatable_readonly(self):
        before = self.snapshot()
        value, raw = self.invoke()
        self.assertEqual(raw, self.invoke()[1])
        self.assertEqual(before, self.snapshot())
        self.assertEqual(value["classification"], "synthetic")
        self.assertFalse(value["execution_verified"])
        self.assertEqual(value["formats"], {"installer": "msi", "portable": "zip"})
        self.assertEqual(len(value["stages"]), 6)
        self.assertTrue(all(s["matched"] for s in value["stages"]))
        self.assertIn("independent execution review required", value["interpretation"])
        self.assertEqual(value["stages"][2]["process_counts"], {"active": 1, "exited": 1, "started": 1})
        self.assertEqual(value["stages"][2]["processes"]["exited"][0]["process"]["pid"], 101)
        self.assertEqual(value["stages"][2]["processes"]["active"][0]["pid"], 202)

    def test_separate_exe_paf_labels(self):
        root = Path(self.temp.name) / "data2"
        ids = demo.create(root, installer_format="exe", portable_format="paf")
        value, _ = self.invoke(args=demo.args_for(root, ids))
        self.assertEqual(value["formats"], {"installer": "exe", "portable": "paf"})
        self.assertEqual(value["classification"], "synthetic")
        self.assertEqual(len(value["stages"][1]["generated_metadata"]), 2)
        self.assertTrue(all("observed digest only" in f["interpretation"] for f in value["stages"][1]["generated_metadata"]))

    def use_exe(self):
        self.root = Path(self.temp.name) / "exe-data"
        self.ids = demo.create(self.root, installer_format="exe", portable_format="zip")
        self.index = self.get("lifecycle-observations.json")
        self.policy = self.get("lifecycle-policy.json")

    def test_expected_generated_journal_missing(self):
        self.use_exe()
        self.mutate("installed", lambda d: d["roots"]["installer-state"]["entries"].pop())
        self.finding("FILE_MISSING")

    def test_generated_metadata_oversized_and_unexpected(self):
        self.use_exe()
        def change(d):
            rows = d["roots"]["installer-state"]["entries"]
            rows[0]["size"] = 4097
            rows.append({"path":"other.json","kind":"file","size":10,"sha256":"1"*64})
        self.mutate("upgraded", change)
        result = self.finding("FILE_MISMATCH")
        self.assertIn("FILE_EXTRA", {f["code"] for f in result["findings"]})

    def test_unexpected_engine_receipt_residue(self):
        self.use_exe()
        def change(d):
            root = d["roots"]["installer-state"]
            root["state"] = "present"
            root["entries"] = [{"path":"install-journal.json","kind":"file","size":10,"sha256":"1"*64}]
        self.mutate("uninstalled", change)
        result = self.finding("FILE_EXTRA")
        self.assertTrue(any(f["code"] == "ROOT_STATE" and f["role"] == "installer-state" for f in result["findings"]))

    def test_disguised_generated_payload_and_malformed_rule_refused(self):
        self.use_exe()
        row = self.policy["stages"][1]["roots"]["installer-state"]["entries"][0]
        saved = copy.deepcopy(row)
        for change in ({"path":"runtime.exe"}, {"max_bytes":0}, {"reason":""}, {"path":"*.json"}):
            row.clear()
            row.update(saved, **change)
            self.write_policy()
            self.finding("INVALID_INPUT", 2)
        row.clear()
        row.update(saved)
        self.policy["stages"][1]["roots"]["install"]["entries"].append(copy.deepcopy(saved))
        self.write_policy()
        self.finding("INVALID_INPUT", 2)

    def test_intended_engine_state_retention_requires_reason_and_exact_files(self):
        self.use_exe()
        retained = {"path":"audit.json","kind":"file","size":10,"sha256":"1"*64}
        for stage in self.policy["stages"][3:]:
            root = stage["roots"]["installer-state"]
            root.update(state="present", entries=[copy.deepcopy(retained)])
        self.write_policy()
        self.finding("INVALID_INPUT", 2)
        self.policy["installer_state_retention_reason"] = "Synthetic documented retained audit record."
        self.write_policy()
        self.index["policy_sha256"] = self.ids["policy"]["sha256"]
        for row in self.index["receipts"]:
            receipt = self.get(row["receipt"]["name"])
            receipt["policy_sha256"] = self.ids["policy"]["sha256"]
            if row["stage"] in ("uninstalled", "portable-old", "portable-relocated"):
                receipt["roots"]["installer-state"].update(state="present",entries=[copy.deepcopy(retained)])
            row["receipt"] = demo.put(self.root, row["receipt"]["name"], demo.raw_json(receipt))
        self.write_index()
        value, _ = self.invoke()
        self.assertEqual(value["installer_state_retention_reason"], self.policy["installer_state_retention_reason"])
        self.mutate("portable-relocated", lambda d: d["roots"]["installer-state"]["entries"][0].update(sha256="2"*64))
        result = self.finding("FILE_MISMATCH")
        self.assertIn("RETAINED_ENGINE_DRIFT", {f["code"] for f in result["findings"]})

    def test_legacy_plan_cli_unchanged(self):
        before = self.snapshot()
        proc = subprocess.run([sys.executable, "-B", str(CLI), str(self.root),
                               "--plan-sha256", self.ids["plan"]["sha256"]], capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        doc = json.loads(proc.stdout)
        self.assertEqual(doc["artifact_count"], 5)
        self.assertEqual(doc["check_count"], 6)
        self.assertEqual(doc["interpretation"], "exact bytes only; no execution")
        self.assertEqual(before, self.snapshot())

    def test_legacy_intake_cannot_promote_lifecycle_raw_to_native(self):
        row = self.index["receipts"][0]
        obs = {"schema": 1, "plan_sha256": self.ids["plan"]["sha256"],
               "observations": [{"id": "before", "kind": "synthetic",
                                 "observation": "pass", "raw_receipt": row["receipt"]}]}
        demo.put(self.root, "legacy-observations.json", demo.raw_json(obs))
        proc = subprocess.run([sys.executable, "-B", str(CLI), str(self.root),
                               "--plan-sha256", self.ids["plan"]["sha256"], "--observations", "legacy-observations.json"],
                              capture_output=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"dedicated scoped lifecycle", proc.stderr)

    def test_package_hash_mismatch(self):
        (self.root / "demo-v1.msi").write_bytes(b"unreviewed")
        self.finding("EVIDENCE_BYTES")

    def test_policy_and_index_readback_hash(self):
        (self.root / "lifecycle-policy.json").write_bytes(b"{}")
        self.finding("EVIDENCE_BYTES")
        self.write_policy()
        (self.root / "lifecycle-observations.json").write_bytes(b"{}")
        self.finding("EVIDENCE_BYTES")

    def test_receipt_wrong_bytes_or_missing(self):
        row, _ = self.stage("upgraded")
        target = self.root / row["receipt"]["name"]
        target.write_bytes(b"changed")
        self.finding("RECEIPT_BYTES")
        target.unlink()
        self.finding("RECEIPT_BYTES")

    def test_skip_missing_failure(self):
        row, _ = self.stage("upgraded")
        row.update(status="skipped", receipt=None)
        self.write_index()
        self.finding("STAGE_MISSING")
        self.index["receipts"].remove(row)
        self.write_index()
        self.finding("STAGE_MISSING")
        row, _ = self.stage("installed")
        row["status"] = "failed"
        self.write_index()
        self.finding("STAGE_FAILED")

    def test_stale_run_package_sequence_classification(self):
        self.mutate("upgraded", lambda d: d.update(run_id="old-run", package_sha256="a"*64,
            sequence=2, classification="native", environment_id="wrong-guest"))
        self.finding("RECEIPT_STALE")
        self.index["run_id"] = "old-run"
        self.write_index()
        self.finding("INDEX_STALE")

    def test_exits_and_restart_required(self):
        def change(doc):
            doc["operation_exit_code"] = 3010
            doc["processes"]["exited"][0]["exit_code"] = 1
            doc["processes"]["started"][0]["creation"] = 1000
            doc["processes"]["active"][0]["creation"] = 1000
        self.mutate("upgraded", change)
        result = self.finding("OPERATION_EXIT")
        self.assertIn("PROCESS_EXIT", {f["code"] for f in result["findings"]})
        self.assertIn("PROCESS_RESTART", {f["code"] for f in result["findings"]})

    def test_pid_identity_and_wrong_image(self):
        def change(doc):
            doc["processes"]["exited"][0]["process"]["pid"] = 987
            doc["processes"]["started"][0]["sha256"] = "c"*64
            doc["processes"]["active"][0]["sha256"] = "c"*64
        self.mutate("upgraded", change)
        result = self.finding("PROCESS_CHAIN")
        self.assertIn("PROCESS_START", {f["code"] for f in result["findings"]})

    def test_retention_lost_or_modified(self):
        def change(doc):
            state = doc["roots"]["user-state"]["entries"]
            state[1]["sha256"] = "d"*64
            del state[2]
        self.mutate("uninstalled", change)
        result = self.finding("FILE_MISMATCH")
        self.assertIn("FILE_MISSING", {f["code"] for f in result["findings"]})

    def test_uninstall_residue_and_wrong_location(self):
        def change(doc):
            root = doc["roots"]["install"]
            root["state"] = "present"
            root["scope_sha256"] = "e"*64
            root["entries"] = [{"kind":"file","path":"orphan.exe","size":1,"sha256":"1"*64}]
        self.mutate("uninstalled", change)
        result = self.finding("FILE_EXTRA")
        self.assertIn("ROOT_SCOPE", {f["code"] for f in result["findings"]})
        self.assertIn("ROOT_STATE", {f["code"] for f in result["findings"]})

    def test_registry_removed_and_retained_digest(self):
        def change(doc):
            doc["registry"][0].update(state="present", type="REG_SZ", sha256="2"*64)
            doc["registry"][1]["sha256"] = "3"*64
            doc["registry"].pop()
        self.mutate("uninstalled", change)
        result = self.finding("REGISTRY_MISMATCH")
        self.assertEqual(sum(f["code"] == "REGISTRY_MISMATCH" for f in result["findings"]), 3)

    def test_portable_old_recreated_and_not_closed(self):
        def change(doc):
            doc["roots"]["portable-old"]["state"] = "present"
            doc["processes"]["active"] = copy.deepcopy(doc["processes"]["started"])
            doc["processes"]["exited"] = []
        self.mutate("portable-relocated", change)
        result = self.finding("ROOT_STATE")
        self.assertIn("PORTABLE_PROCESS", {f["code"] for f in result["findings"]})

    def test_unobserved_root_and_registry_fail(self):
        def change(doc):
            doc["roots"]["user-state"].update(state="unobserved", entries=[])
            doc["registry"][0].update(state="unobserved", type=None, sha256=None)
        self.mutate("upgraded", change)
        result = self.finding("ROOT_STATE")
        self.assertIn("REGISTRY_MISMATCH", {f["code"] for f in result["findings"]})

    def test_policy_cannot_allow_install_root_residue_or_unbounded_retention(self):
        self.policy["stages"][3]["roots"]["install"]["state"] = "present"
        self.write_policy()
        self.finding("INVALID_INPUT", 2)
        self.policy["stages"][3]["roots"]["install"]["state"] = "absent"
        self.policy["stages"][3]["roots"]["user-state"]["entries"].append({"path":"orphan.exe","kind":"file","size":1,"sha256":"1"*64})
        self.write_policy()
        self.finding("INVALID_INPUT", 2)

    def test_policy_payload_and_retained_sentinel_cannot_drift(self):
        self.policy["stages"][2]["roots"]["install"]["entries"][0]["sha256"] = "a"*64
        self.write_policy()
        self.finding("INVALID_INPUT", 2)

    def test_malformed_unknown_and_raw_registry_value_refused(self):
        self.mutate("installed", lambda d: d["registry"][0].update(raw_value="not permitted"))
        self.finding("INVALID_INPUT", 2)

    def test_path_traversal_and_sensitive_path(self):
        for path in ("../outside", "C:/outside", "CON.txt", ".env", "credentials.json"):
            self.mutate("installed", lambda d: d["roots"]["install"]["entries"][0].update(path=path))
            result = self.finding("INVALID_INPUT", 2)
            self.assertNotIn(path.encode(), demo.raw_json(result))

    def test_duplicate_receipt_and_unsafe_filename(self):
        self.index["receipts"][1]["receipt"] = copy.deepcopy(self.index["receipts"][0]["receipt"])
        self.write_index()
        self.finding("INVALID_INPUT", 2)
        self.index["receipts"][1]["receipt"]["sha256"] = "a"*64
        self.index["receipts"][1]["receipt"]["name"] = "../outside.json"
        self.write_index()
        self.finding("INVALID_INPUT", 2)

    def test_malformed_json_and_input_bound(self):
        self.ids["policy"] = demo.put(self.root, "lifecycle-policy.json", b'{"schema":1,"schema":1}')
        self.finding("INVALID_INPUT", 2)
        self.ids["policy"] = demo.put(self.root, "lifecycle-policy.json", b"x" * (256*1024+1))
        self.finding("INVALID_INPUT", 2)

    def test_invalid_invocation_help(self):
        self.invoke(code=2, args=[str(self.root), "--json", "--lifecycle-policy", "lifecycle-policy.json"])
        value, _ = self.invoke(args=["--json", "--help"])
        self.assertIn("help", value)

    def test_hardlink_artifact_refused(self):
        target = self.root / "demo-v1.msi"
        other = Path(self.temp.name) / "other"
        os.link(target, other)
        self.finding("INVALID_INPUT", 2)

    def test_symlink_receipt_refused(self):
        row, _ = self.stage("before")
        path = self.root / row["receipt"]["name"]
        outside = Path(self.temp.name) / "outside.json"
        path.replace(outside)
        try:
            path.symlink_to(outside)
        except OSError:
            self.skipTest("ordinary symlink privilege unavailable")
        self.finding("INVALID_INPUT", 2)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFO test")
    def test_fifo_receipt_refused(self):
        row, _ = self.stage("before")
        path = self.root / row["receipt"]["name"]
        path.unlink()
        os.mkfifo(path)
        self.finding("INVALID_INPUT", 2)

    @unittest.skipUnless(os.name == "nt", "Windows junction test")
    def test_junction_root_refused(self):
        junction = Path(self.temp.name) / "junction"
        proc = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(self.root)],
                              capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        try:
            self.invoke(code=2, args=demo.args_for(junction, self.ids))
        finally:
            junction.rmdir()


if __name__ == "__main__":
    if sys.argv[1:] == ["--example"]:
        example = LifecycleTests()
        try:
            example.setUp()
            _, output = example.invoke()
            sys.stdout.buffer.write(output)
        finally:
            example.doCleanups()
    else:
        unittest.main(verbosity=2)
