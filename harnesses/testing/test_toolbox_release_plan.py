"""Synthetic tests for the Toolbox release planner."""
from contextlib import redirect_stdout
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "testing" / "toolbox-release-plan.py"
spec = importlib.util.spec_from_file_location("release_plan", SCRIPT)
plan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plan)


def stage(name, kind, deps=(), secs=1, **extras):
    return dict(id=name, kind=kind, deps=list(deps), duration_sec=secs, **extras)


class PlannerTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.graph = self.root / "graph.json"
        self.receipt = self.root / "receipt.json"

    def prepare(self, rows, receipts=None, stale=False):
        raw = json.dumps({"schema": 1, "stages": rows}).encode()
        self.graph.write_bytes(raw)
        if receipts is not None:
            graph_hash = "0" * 64 if stale else sha256(raw).hexdigest()
            self.receipt.write_text(json.dumps({"schema": 1, "graph_sha256": graph_hash,
                                                "stages": receipts}), encoding="utf-8")

    def run_plan(self, reuse=False):
        args = [str(self.graph)]
        if reuse:
            args += ["--receipt", str(self.receipt), "--artifact-root", str(self.root)]
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = plan.main(args)
        return code, json.loads(stdout.getvalue())

    def cacheable(self, name="build", kind="build", deps=(), src="source", out="binary"):
        for item in (src, out):
            (self.root / item).write_text(item, encoding="utf-8")
        def h(item):
            return sha256((self.root / item).read_bytes()).hexdigest()
        fp = dict(source_sha256="a" * 64, tool_sha256="b" * 64, tool="compiler",
                  version="1.2", inputs={src: h(src)}, outputs={out: h(out)})
        return stage(name, kind, deps, 4, cacheable=True, deterministic=True, fingerprint=fp)

    def test_critical_path_includes_required_stages_and_is_stable(self):
        self.prepare([
            stage("publish", "publish", ["verify"], 2),
            stage("verify", "verify", ["build", "tests"], 3),
            stage("tests", "test", secs=9),
            stage("build", "build", secs=5),
        ])
        code, data = self.run_plan()
        self.assertEqual(code, 0)
        self.assertFalse(data["executed"])
        self.assertFalse(data["writes"])
        self.assertEqual(data["estimated_serial_duration_sec"], 19)
        self.assertEqual(data["estimated_critical_path"],
                         {"duration_sec": 14, "stages": ["tests", "verify", "publish"]})

    def test_refuses_cycle_unknown_and_case_ambiguous_names(self):
        for rows in (
                [stage("a", "build", ["b"]), stage("b", "test", ["a"])],
                [stage("a", "build", ["not-present"])],
                [stage("Build", "build"), stage("build", "build")]):
            self.prepare(rows)
            self.assertEqual(self.run_plan()[0], 2)

    def test_reuses_only_when_live_input_and_output_match(self):
        build = self.cacheable()
        self.prepare([build], {"build": {"status": "passed", "fingerprint": build["fingerprint"]}})
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        code, doc = self.run_plan(True)
        self.assertEqual(code, 0)
        self.assertEqual(doc["stages"][0]["action"], "reuse_candidate")
        self.assertEqual(doc["estimated_critical_path"]["duration_sec"], 0)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
        (self.root / "binary").write_bytes(b"changed")
        self.assertEqual(self.run_plan(True)[1]["stages"][0]["reason"],
                         "artifact_evidence_not_verified")

    def test_critical_stages_never_reused(self):
        for kind in ("verify", "manual", "sign", "publish"):
            row = self.cacheable(kind, kind)
            self.prepare([row], {kind: {"status": "passed", "fingerprint": row["fingerprint"]}})
            data = self.run_plan(True)[1]
            self.assertEqual(data["stages"][0]["reason"], "required_fresh_stage")

    def test_receipt_graph_mismatch_is_miss_and_dependency_propagates(self):
        row = self.cacheable(deps=["validate"])
        rows = [row, stage("validate", "verify")]
        prior = {"build": {"status": "passed", "fingerprint": row["fingerprint"]}}
        self.prepare(rows, prior)
        data = self.run_plan(True)[1]
        self.assertEqual(data["stages"][1]["reason"], "dependency_requires_run")
        row["deps"] = []
        self.prepare([row], prior, stale=True)
        self.assertEqual(self.run_plan(True)[1]["stages"][0]["reason"], "receipt_graph_mismatch")

    def test_refuses_escape_and_duplicate_output_owners(self):
        row = self.cacheable()
        second = self.cacheable("test", "test")
        self.prepare([row, second])
        self.assertEqual(self.run_plan()[0], 2)
        row["fingerprint"]["inputs"]["../outside"] = "c" * 64
        self.prepare([row])
        self.assertEqual(self.run_plan()[0], 2)


if __name__ == "__main__":
    unittest.main()
