#!/usr/bin/env python3
"""Actual CLI handoff tests with an ephemeral real Git checkout and original fixtures."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/testing/agent-handoff.py"
CTX = ROOT / "tools/testing/ctxslice.py"
FIXTURE = ROOT / "fixtures/testing/agent-handoff"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


class HandoffTests(unittest.TestCase):
    def test_repository_instruction_budget_and_scoped_routes(self):
        root = (ROOT / "AGENTS.md").read_bytes()
        # Normalize line endings for the tracked content budget on Windows too.
        root = root.replace(b"\r\n", b"\n")
        self.assertLessEqual(len(root), 4096)
        self.assertLessEqual(len(root.splitlines()), 80)
        routes = {
            "tools/godot/AGENTS.md": ("check-scenes", "sim-combat", "verify-build"),
            "tools/testing/AGENTS.md": ("check-surface", "check-hygiene", "check-artifacts",
                                        "check-layout", "impact", "diff-audit", "minimize",
                                        "ledger query", "agent-handoff.py"),
            "harnesses/wow/AGENTS.md": ("toc_validator.py --audit",),
            "harnesses/windows/qualification/AGENTS.md": ("test_lifecycle.py --example",
                                                         "qualification.py",
                                                         "test_fixed_lifecycle_source.py"),
        }
        for rel, snippets in routes.items():
            self.assertIn(("](" + rel + ")").encode(), root)
            note = ROOT / rel
            body = note.read_text(encoding="utf-8")
            self.assertIn("Read the [root instructions]", body)
            for snippet in snippets:
                self.assertIn(snippet, body)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.root = self.home / "repo"
        self.evidence = self.home / "evidence"
        self.root.mkdir()
        self.evidence.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "synthetic@example.invalid")
        self.git("config", "user.name", "Synthetic Fixture")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.hooksPath", os.devnull)
        (self.root / "src").mkdir()
        (self.root / "AGENTS.md").write_bytes((FIXTURE / "AGENTS.md").read_bytes().replace(b"\r\n", b"\n"))
        self.source = self.root / "src/demo.py"
        self.source.write_bytes((FIXTURE / "before.py").read_bytes().replace(b"\r\n", b"\n"))
        self.git("add", "--", "AGENTS.md", "src/demo.py")
        self.git("commit", "-qm", "Synthetic baseline")
        self.source.write_bytes((FIXTURE / "after.py").read_bytes().replace(b"\r\n", b"\n"))
        self.git("add", "--", "src/demo.py")
        self.scope = self.source_scope("index")
        self.make_request()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], stderr=subprocess.DEVNULL,
                                       stdin=subprocess.DEVNULL, timeout=15)

    def source_scope(self, mode):
        head = self.git("rev-parse", "HEAD").decode().strip()
        return {"base": head, "head": head, "tree": self.git("rev-parse", "HEAD^{tree}").decode().strip(),
                "mode": mode, "selected": [{"path": "src/demo.py",
                "index_oid": self.git("rev-parse", ":src/demo.py").decode().strip(),
                "index_sha256": sha(self.git("show", ":src/demo.py")),
                "working_sha256": sha(self.source.read_bytes())}]}

    def pin(self, name, raw=None, root=None):
        path = (root or self.evidence) / name
        if raw is not None:
            path.write_bytes(raw)
        return {"path": name, "sha256": sha(path.read_bytes())}

    def pin_json(self, name, value):
        return self.pin(name, canonical(value) + b"\n")

    def make_request(self):
        mode = self.scope["mode"]
        flags = ["--cached"] if mode == "index" else []
        diff = self.git("diff", *flags, "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color",
                        "--full-index", self.scope["base"], "--", "src/demo.py")
        ctx = subprocess.run([sys.executable, "-B", str(CTX), "diff", "--root", str(self.root),
                              "--base", self.scope["base"], "--file", "src/demo.py", "--hops", "0",
                              "--budget", "12000", "--no-cache", *(["--working"] if mode != "index" else [])],
                             capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
        self.assertEqual(ctx.returncode, 0, ctx.stdout + ctx.stderr)
        self.assertEqual(ctx.stderr, b"")
        receipt = {"schema": 1, "id": "synthetic-check", "head": self.scope["head"], "tree": self.scope["tree"],
                   "selection_sha256": sha(canonical(self.scope)), "status": "pass",
                   "artifacts": [self.pin("gate.txt", (FIXTURE / "gate.txt").read_bytes())]}
        state = {"head": self.scope["head"], "changes": {"clean": False,
                 "staged": 1, "unstaged": 1 if mode != "index" else 0, "untracked_entries": 0, "conflicted": 0}}
        self.request = {"schema": 1, "source": self.scope, "state": self.pin_json("state.json", state),
                        "diff": self.pin("saved.diff", diff), "context": self.pin("ctx.json", ctx.stdout),
                        "rules": [self.pin("AGENTS.md", root=self.root)],
                        "gates": [{"id": "synthetic-check", "receipt": self.pin_json("receipt.json", receipt)}],
                        "blockers": [], "next_task": "Check the synthetic score."}
        self.save()

    def save(self):
        self.pin_json("request.json", self.request)

    def read_json(self, name):
        return json.loads((self.evidence / name).read_bytes())

    def invoke(self, code=0, extra=(), machine=True, evidence=None, cli=CLI):
        cmd = [sys.executable, "-I", "-B", str(cli), "--root", str(self.root),
               "--evidence-root", str(evidence or self.evidence), "--request", "request.json", *extra]
        if machine:
            cmd += ["--json"]
        result = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(result.stderr, b"")
        if not machine:
            return result.stdout
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertNotIn(str(self.home).encode(), result.stdout)
        value = json.loads(result.stdout)
        self.assertEqual(value["ok"], code == 0, value)
        self.assertEqual(len(value["findings"]), value["counts"]["findings"])
        return value, result.stdout

    def codes(self, expected, code=1):
        value, _ = self.invoke(code)
        self.assertIn(expected, {r["code"] for r in value["findings"]})
        return value

    def hashes(self):
        return {p.relative_to(self.home).as_posix(): sha(p.read_bytes()) for p in self.home.rglob("*") if p.is_file()}

    def known_gate(self, kind="softgate", exit_code=0, instance="run-01-check-1", name="synthetic-check"):
        # Actual generic gate envelopes from inert reviewed repository fixtures.
        scripts = {
            "softgate": ("tools/testing/softgate.py", "check-layout --root fixtures/testing/softgate --policy layout-policy.json"),
            "gamegate": ("tools/godot/gamegate.py", "check-scenes --root fixtures/godot/gamegate/project"),
            "opsforge": ("tools/testing/opsforge.py", "impact --root fixtures/testing/opsforge --diff changes.diff --policy impact-policy.json"),
        }
        script, flags = scripts[kind]
        # Subject is the actual selected synthetic policy/fixture, not an
        # invented package. On invocation error it remains the intended subject.
        subjects = {"softgate": "fixtures/testing/softgate/layout-policy.json",
                    "gamegate": "fixtures/godot/gamegate/project/project.godot",
                    "opsforge": "fixtures/testing/opsforge/impact-policy.json"}
        subject_path = ROOT / subjects[kind]
        if exit_code == 2:
            flags = "invalid-subcommand"
        if exit_code == 1:
            self.assertEqual(kind, "softgate")
            fixture = self.home / "failed-softgate"
            shutil.copytree(ROOT / "fixtures/testing/softgate", fixture)
            with (fixture / "src/demo.py").open("a", encoding="utf-8") as stream:
                stream.write("\n# FORBIDDEN_MARKER\n")
            # Use a list rather than splitting an absolute path containing spaces.
            args = ["check-hygiene", "--root", str(fixture), "--policy", "hygiene-policy.json"]
            subject_path = fixture / "hygiene-policy.json"
        else:
            args = flags.split()
        job = subprocess.run([sys.executable, "-I", "-B", script, *args, "--json"],
                             cwd=ROOT, capture_output=True, timeout=20)
        self.assertEqual(job.returncode, exit_code, job.stdout)
        subject = self.pin(name + "-subject.txt", subject_path.read_bytes())
        environment = canonical({"platform": sys.platform, "python": list(sys.version_info[:3])})
        execution = {"owner": "fixture-owner", "instance": instance, "kind": kind,
                     "definition_sha256": sha((ROOT / script).read_bytes()),
                     "environment_sha256": sha(environment),
                     "input_sha256": sha(canonical({"args": args, "subject_sha256": subject["sha256"]})),
                     "subject_sha256": subject["sha256"], "original_exit": job.returncode,
                     "stdout": self.pin(name + "-stdout.json", job.stdout),
                     "stderr": self.pin(name + "-stderr.txt", job.stderr)}
        receipt = {"schema": 2, "id": name, "head": self.scope["head"], "tree": self.scope["tree"],
                   "selection_sha256": sha(canonical(self.scope)),
                   "status": {0: "pass", 1: "fail", 2: "error"}[exit_code],
                   "artifacts": [subject],
                   "execution": execution}
        return {"id": name, "receipt": self.pin_json(name + "-receipt.json", receipt),
                "execution": execution}

    def save_v2(self, gates):
        self.request["schema"] = 2
        self.request["gates"] = gates
        self.save()
        return ("--request-sha256", sha((self.evidence / "request.json").read_bytes()))

    def test_v2_known_gate_actual_envelopes(self):
        gates = [self.known_gate(kind, name=kind + "-check", instance="run-" + kind)
                 for kind in ("softgate", "gamegate", "opsforge")]
        extra = self.save_v2(gates)
        before = self.hashes()
        value, raw = self.invoke(extra=extra)
        self.assertEqual(before, self.hashes())
        self.assertEqual(raw, self.invoke(extra=extra)[1])
        self.assertEqual(value["schema"], 2)
        for gate in value["gates"]:
            self.assertEqual(gate["execution"]["original_exit"], 0)
            self.assertEqual(gate["execution"]["owner"], "fixture-owner")
            self.assertEqual(gate["execution"]["report_state"], "validated-envelope")
            self.assertEqual(gate["execution"]["stdout"]["state"], "bytes-match")
            self.assertEqual(gate["execution"]["stderr"]["state"], "bytes-match")
        self.invoke(2)  # Required reviewed request digest absent.
        self.invoke(2, extra=("--request-sha256", "f"*64))

    def test_v2_requires_reviewed_sibling_no_target_import(self):
        # Emulate the trusted tool install missing only the v2 validator.
        # A fake same-named target module must never be imported.
        tools = self.home / "trusted-tools"
        testing, godot = tools / "testing", tools / "godot"
        testing.mkdir(parents=True)
        godot.mkdir()
        for name in ("agent-handoff.py", "opsforge.py", "softgate.py"):
            shutil.copyfile(ROOT / "tools/testing" / name, testing / name)
        shutil.copyfile(ROOT / "tools/godot/gamegate.py", godot / "gamegate.py")
        fake = self.root / "failure-brief.py"
        fake.write_text("raise AssertionError('target must not execute')", encoding="utf-8")
        cli = testing / "agent-handoff.py"
        self.invoke(0, cli=cli)  # V1 still works without v2 sibling.
        extra = self.save_v2([self.known_gate()])
        value, _ = self.invoke(2, extra=extra, cli=cli)
        self.assertIn("TOOL_DEPENDENCY", {row["code"] for row in value["findings"]})
        self.assertNotIn("gates", value)
        self.assertTrue(fake.exists())

    def test_v2_duplicate_and_distinct_execution_instances(self):
        first = self.known_gate()
        second = self.known_gate(name="same-check")
        self.invoke(2, extra=self.save_v2([first, second]))
        second = self.known_gate(name="repeat-check", instance="run-02-check-1")
        self.invoke(0, extra=self.save_v2([first, second]))

    def test_v2_wrong_execution_and_original_exit(self):
        gate = self.known_gate()
        receipt = self.read_json("synthetic-check-receipt.json")
        for key, changed in (("owner","other-owner"), ("definition_sha256","a"*64),
                             ("environment_sha256","b"*64), ("input_sha256","c"*64),
                             ("subject_sha256","e"*64), ("original_exit",1)):
            revised = {**receipt, "execution": {**receipt["execution"], key: changed}}
            changed_gate = {**gate, "receipt": self.pin_json("synthetic-check-receipt.json", revised)}
            value, _ = self.invoke(1, extra=self.save_v2([changed_gate]))
            self.assertIn("GATE_EXECUTION_MISMATCH", {x["code"] for x in value["findings"]})
        for exit_code in (1, 2):
            gate = self.known_gate(exit_code=exit_code)
            value, _ = self.invoke(1, extra=self.save_v2([gate]))
            self.assertEqual(value["gates"][0]["execution"]["original_exit"], exit_code)
            self.assertEqual(value["gates"][0]["execution"]["report_state"], "validated-envelope")
            self.assertIn("GATE_NOT_PASS", {x["code"] for x in value["findings"]})
            receipt = self.read_json("synthetic-check-receipt.json")
            receipt["status"] = "pass"
            forged = {**gate, "receipt": self.pin_json("synthetic-check-receipt.json", receipt)}
            value, _ = self.invoke(1, extra=self.save_v2([forged]))
            self.assertIn("GATE_EXIT_MISMATCH", {x["code"] for x in value["findings"]})
        gate = self.known_gate()
        receipt = self.read_json("synthetic-check-receipt.json")
        wrong = {**gate["execution"], "subject_sha256": "e"*64}
        receipt["execution"] = wrong
        gate = {**gate, "execution": wrong, "receipt": self.pin_json("synthetic-check-receipt.json", receipt)}
        value, _ = self.invoke(1, extra=self.save_v2([gate]))
        self.assertIn("GATE_SUBJECT_MISMATCH", {x["code"] for x in value["findings"]})

    def test_v2_raw_stream_missing_changed_or_view(self):
        gate = self.known_gate()
        extra = self.save_v2([gate])
        (self.evidence / gate["execution"]["stderr"]["path"]).unlink()
        self.invoke(1, extra=extra)
        gate = self.known_gate()
        extra = self.save_v2([gate])
        (self.evidence / gate["execution"]["stdout"]["path"]).write_bytes(b"changed")
        self.invoke(1, extra=extra)
        gate = self.known_gate()
        receipt = self.read_json("synthetic-check-receipt.json")
        # Even properly hashed and consistently declared derived view is not a raw report.
        view = {"report_sha256": "a"*64, "reported_gate_exit": 0, "findings_total": 0}
        execution = {**gate["execution"], "stdout": self.pin_json("derived-view.json", view)}
        receipt["execution"] = execution
        gate = {**gate, "execution": execution, "receipt": self.pin_json("synthetic-check-receipt.json", receipt)}
        value, _ = self.invoke(1, extra=self.save_v2([gate]))
        self.assertIn("GATE_REPORT_INVALID", {x["code"] for x in value["findings"]})

    def test_actual_staged_packet_repeatable_readonly(self):
        before = self.hashes()
        value, raw = self.invoke()
        self.assertEqual(raw, self.invoke()[1])
        self.assertEqual(value["source"]["observed"]["head"], self.scope["head"])
        self.assertEqual(value["source"]["observed"]["tree"], self.scope["tree"])
        self.assertTrue(value["source"]["observed"]["selected"][0]["match"])
        self.assertEqual(value["source"]["full_worktree"], "not-inspected")
        self.assertFalse(value["source"]["reconstructable"])
        self.assertEqual(value["saved_state"]["summary"]["state"], "reported-only")
        self.assertEqual(value["gates"][0]["reported_status"], "pass")
        self.assertEqual(value["gates"][0]["artifacts"][0]["state"], "bytes-match")
        self.assertIn("byte matching does not authenticate execution", value["gates"][0]["interpretation"])
        self.assertEqual(value["context"]["packet"]["snapshot"], "index")
        self.assertEqual(value["diff"]["changes"][0]["path"], "src/demo.py")
        self.assertTrue(any("return 2" in x.get("diff", "") for x in value["context"]["packet"]["slices"]))
        self.assertIn(b"agent-handoff: packet", self.invoke(machine=False))
        self.assertEqual(before, self.hashes())

    def test_actual_working_packet(self):
        self.source.write_bytes(b"def score():\n    return 3\n")
        self.scope = self.source_scope("working-selected")
        self.make_request()
        result, _ = self.invoke()
        self.assertEqual(result["context"]["packet"]["snapshot"], "working-selected")
        self.assertTrue(any("return 3" in x.get("diff", "") for x in result["context"]["packet"]["slices"]))

    def test_head_tree_stale(self):
        self.git("commit", "-qm", "Commit staged change")
        self.codes("HEAD_STALE")

    def test_tree_only_stale(self):
        self.scope["tree"] = "a" * 40
        self.save()
        self.codes("HEAD_STALE")

    def test_diff_and_context_coherence(self):
        patch = (self.evidence / "saved.diff").read_bytes().replace(b"+    return 2", b"+    return 8")
        self.request["diff"] = self.pin("saved.diff", patch)
        self.save()
        self.codes("DIFF_SOURCE_MISMATCH")
        self.codes("CONTEXT_DIFF_MISMATCH")

    def test_selected_working_stale(self):
        self.source.write_bytes(b"def score():\n    return 7\n")
        self.codes("WORKING_STALE")

    def test_selected_index_stale(self):
        self.source.write_bytes(b"def score():\n    return 7\n")
        self.git("add", "--", "src/demo.py")
        self.codes("INDEX_STALE")

    def test_selected_index_digest_stale(self):
        self.request["source"]["selected"][0]["index_sha256"] = "0" * 64
        self.save()
        self.codes("INDEX_STALE")

    def test_gate_fail_skip_stale_and_missing(self):
        receipt = self.read_json("receipt.json")
        for state in ("fail", "skipped", "unknown"):
            receipt["status"] = state
            self.request["gates"][0]["receipt"] = self.pin_json("receipt.json", receipt)
            self.save()
            self.codes("GATE_NOT_PASS")
        receipt["status"] = "pass"
        receipt["selection_sha256"] = "a" * 64
        self.request["gates"][0]["receipt"] = self.pin_json("receipt.json", receipt)
        self.save()
        self.codes("GATE_STALE")
        (self.evidence / "receipt.json").unlink()
        self.codes("EVIDENCE_MISSING")

    def test_artifact_wrong_bytes(self):
        (self.evidence / "gate.txt").write_bytes(b"changed")
        self.codes("EVIDENCE_MISMATCH")

    def test_context_scope_truncation_and_stale(self):
        ctx = self.read_json("ctx.json")
        ctx["truncated"] = True
        ctx["omitted"] = {"slices": 1}
        self.request["context"] = self.pin_json("ctx.json", ctx)
        self.save()
        self.codes("CONTEXT_INCOMPLETE")
        ctx["snapshot"] = "working-selected"
        self.request["context"] = self.pin_json("ctx.json", ctx)
        self.save()
        self.codes("CONTEXT_STALE")
        ctx["slices"][0]["file"] = "unselected.py"
        self.request["context"] = self.pin_json("ctx.json", ctx)
        self.save()
        self.codes("SCHEMA", 2)

    def test_omitted_ancestor_and_changed_rules(self):
        (self.root / "src/AGENTS.md").write_bytes(b"Extra rule")
        self.codes("RULE_OMITTED")
        (self.root / "AGENTS.md").write_bytes(b"Changed")
        self.codes("EVIDENCE_MISMATCH")

    def test_state_is_reported_not_live_clean(self):
        state = self.read_json("state.json")
        state["changes"]["untracked_entries"] = 1
        self.request["state"] = self.pin_json("state.json", state)
        self.save()
        self.codes("STATUS_INCOMPLETE")
        state["head"] = "a" * 40
        self.request["state"] = self.pin_json("state.json", state)
        self.save()
        self.codes("STATUS_STALE")

    def test_path_traversal_and_private_name(self):
        for name in ("../gate.txt", ".env", "credentials/token.json", "src/secret.key"):
            self.request["diff"]["path"] = name
            self.save()
            value, _ = self.invoke(2)
            self.assertIn(value["findings"][0]["code"], ("UNSAFE_INPUT", "PRIVATE_PATH"))
            self.assertNotIn(name.encode(), canonical(value))

    def test_malformed_request_and_bad_diff(self):
        self.pin("request.json", b'{"schema":1,"schema":1}')
        self.codes("INVALID_JSON", 2)
        self.request["diff"] = self.pin("saved.diff", b"not a canonical diff\n")
        self.save()
        self.codes("DIFF_FORMAT", 2)

    def test_missing_input_and_limits(self):
        (self.evidence / "ctx.json").unlink()
        self.codes("EVIDENCE_MISSING")
        self.request["context"] = self.pin("ctx.json", b"x" * (48 * 1024 + 1))
        self.save()
        self.codes("INPUT_LIMIT", 2)

    def test_unsafe_symlink(self):
        (self.evidence / "gate.txt").unlink()
        outside = self.home / "outside.txt"
        outside.write_bytes(b"outside")
        try:
            (self.evidence / "gate.txt").symlink_to(outside)
        except OSError:
            self.skipTest("ordinary symlinks unavailable")
        self.codes("UNSAFE_INPUT", 2)

    def test_unsafe_hardlink(self):
        (self.evidence / "gate.txt").unlink()
        outside = self.home / "outside.txt"
        outside.write_bytes(b"outside")
        os.link(outside, self.evidence / "gate.txt")
        self.codes("UNSAFE_INPUT", 2)

    @unittest.skipUnless(os.name == "nt", "Windows junction test")
    def test_unsafe_junction(self):
        outside = self.home / "outside"
        outside.mkdir()
        (outside / "gate.txt").write_bytes(b"outside")
        junction = self.evidence / "junction"
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(outside)],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        receipt = self.read_json("receipt.json")
        receipt["artifacts"][0]["path"] = "junction/gate.txt"
        self.request["gates"][0]["receipt"] = self.pin_json("receipt.json", receipt)
        self.save()
        try:
            self.codes("UNSAFE_INPUT", 2)
        finally:
            junction.rmdir()

    @unittest.skipUnless(hasattr(os, "mkfifo"), "POSIX FIFO test")
    def test_unsafe_fifo(self):
        (self.evidence / "gate.txt").unlink()
        os.mkfifo(self.evidence / "gate.txt")
        self.codes("UNSAFE_INPUT", 2)

    def test_forbidden_external_filter_not_invoked(self):
        # A clean/process or fsmonitor setting would invoke an arbitrary
        # command if a naive implementation ran worktree status/diffs.
        self.git("config", "filter.synthetic.clean", "false")
        self.git("config", "filter.synthetic.required", "true")
        self.git("config", "core.fsmonitor", "false")
        (self.root / ".gitattributes").write_bytes(b"*.py filter=synthetic\n")
        # Saved summary does not claim the new untracked file was observed.
        value, _ = self.invoke()
        self.assertEqual(value["source"]["full_worktree"], "not-inspected")

    def test_output_limit_is_explicit(self):
        # Multiple bounded ancestor rule files can still exceed combined
        # output due to JSON escaping; no silent crop or enormous stdout.
        self.request["rules"][0] = self.pin("AGENTS.md", ("é" * 30000).encode("utf-8"), root=self.root)
        self.request["rules"].append(self.pin("src/AGENTS.md", ("é" * 30000).encode("utf-8"), root=self.root))
        self.save()
        self.codes("OUTPUT_LIMIT", 2)

    def test_invalid_invocation(self):
        self.invoke(2, extra=("--not-an-option",))
        result = subprocess.run([sys.executable, "-I", "-B", str(CLI), "--json", "--help"], capture_output=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b"")
        self.assertIn("help", json.loads(result.stdout))


if __name__ == "__main__":
    if sys.argv[1:] == ["--example"]:
        # The demo creates and destroys only its own temporary synthetic Git
        # repo, then prints the actual production CLI packet.
        demo = HandoffTests()
        try:
            demo.setUp()
            _, packet = demo.invoke()
            sys.stdout.buffer.write(packet)
        finally:
            demo.doCleanups()
    else:
        unittest.main(verbosity=2)
