"""Black-box tests for the checked-in ctxslice entry point."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "tools/testing/ctxslice.py"


class ContextSliceTests(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory(prefix="ctxslice test ")
        self.addCleanup(box.cleanup)
        self.root = Path(box.name)
        self.make("src/core.py", "import math\n\ndef run_job(value):\n    return helper(value)\n\n"
                  "def helper(value):\n    return math.ceil(value)\n\n"
                  "def caller():\n    return run_job(2)\n")
        self.make("src/types.rs", "pub struct Ticket {\n    id: i32,\n}\n\n"
                  "pub fn run(job: Ticket) -> i32 {\n    job.id\n}\n")
        self.make("src/duplicate.log", "\u001b[31m03:36:59\u001b[0m [build] src/core.py:4:8: error: overflow\n"
                  "[build] src/core.py:4:8: error: overflow\n"
                  "PASS 400 noisy lines would go here\n")

    def make(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8", newline="\n")
        return file

    def run_cli(self, mode, *flags, wanted=0):
        run = subprocess.run([sys.executable, "-B", str(SCRIPT), mode, "--root", str(self.root),
                              *[str(x) for x in flags]], capture_output=True, timeout=15)
        self.assertEqual(run.returncode, wanted, (run.stdout, run.stderr))
        if wanted == 2:
            self.assertEqual(run.stdout, b"")
        return run

    def setup_git(self, *paths):
        if not shutil.which("git"):
            self.skipTest("Git not available")
        self.git("init", "-q")
        self.git("config", "user.name", "Context Fixture")
        self.git("config", "user.email", "context-fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.git("add", "--", *paths)
        self.git("commit", "-qm", "fixture baseline")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True,
                              check=True, timeout=15)

    def test_errors_filters_repeats_and_gate_prefix(self):
        raw = self.run_cli("errors", "--log", self.root / "src/duplicate.log", "--pad", 1).stdout
        doc = json.loads(raw)
        self.assertEqual(doc["diagnostics"][0]["file"], "src/core.py")
        self.assertEqual(doc["diagnostics"][0]["count"], 2)
        self.assertEqual(doc["slices"][0]["start_line"], 3)
        self.assertIn("def run_job", doc["slices"][0]["code"])
        self.assertNotIn("noisy", raw.decode())

    def test_external_log_anchor_is_not_read(self):
        log = self.make("input.log", "../../external.py:5: error: cannot load\n")
        item = json.loads(self.run_cli("errors", "--log", log, wanted=1).stdout)
        self.assertIsNone(item["diagnostics"][0]["file"])
        self.assertFalse(item["slices"])

    def test_symbol_neighbors_and_referenced_import(self):
        self.setup_git("src")
        raw = self.run_cli("symbol", "--file", "src/core.py", "--name", "helper").stdout
        doc = json.loads(raw)
        self.assertIn("math", "".join(p["code"] for p in doc["slices"]))
        rust = json.loads(self.run_cli("symbol", "--file", "src/types.rs", "--name", "run").stdout)
        self.assertIn("Ticket", {v["name"] for v in rust["symbols"]})

    def test_committed_symbol_does_not_mix_index_or_worktree_bytes(self):
        self.setup_git("src")
        revision = self.git("rev-parse", "HEAD").stdout.decode().strip()
        self.make("src/core.py", "def run_job(value):\n    return 'staged marker'\n")
        self.git("add", "src/core.py")
        self.make("src/core.py", "def run_job(value):\n    return 'working marker'\n")
        flags = ("--file", "src/core.py", "--name", "run_job", "--revision", revision)
        raw = self.run_cli("symbol", *flags).stdout
        self.assertEqual((json.loads(raw)["revision"], json.loads(raw)["snapshot"]),
                         (revision, "commit"))
        self.assertIn(b"return helper(value)", raw)
        self.assertNotIn(b"staged marker", raw)
        self.assertNotIn(b"working marker", raw)
        self.assertIn(b"Source revision:", self.run_cli("symbol", *flags, "--format", "md").stdout)
        self.run_cli("symbol", *flags, "--hops", 1, wanted=2)
        self.run_cli("symbol", "--file", "src/core.py", "--name", "run_job",
                     "--revision", revision[:8], wanted=2)
        self.make("src/late.py", "def run_job():\n    return 9\n")
        self.run_cli("symbol", "--file", "src/late.py", "--name", "run_job",
                     "--revision", revision, wanted=2)

    def test_committed_symbol_refuses_git_link_and_sensitive_file(self):
        self.make(".env.py", "def run_job():\n    return 9\n")
        self.setup_git("src", ".env.py")
        blob = self.git("rev-parse", "HEAD:src/core.py").stdout.decode().strip()
        # Store Python-looking bytes as a link without needing OS symlink permission.
        self.git("update-index", "--add", "--cacheinfo", f"120000,{blob},src/link.py")
        self.git("commit", "-qm", "synthetic link entry")
        commit = self.git("rev-parse", "HEAD").stdout.decode().strip()
        for path in ("src/link.py", ".env.py", "src"):
            with self.subTest(path=path):
                self.run_cli("symbol", "--file", path, "--name", "run_job",
                             "--revision", commit, wanted=2)
        self.run_cli("symbol", "--file", "src/core.py", "--name", "run_job",
                     "--revision", blob, wanted=2)

    def test_diff_stage_snapshot_and_direct_callers(self):
        self.make("target/generated.py", "a = 1\n")
        self.setup_git("src", "target")
        original = (self.root / "src/core.py").read_text()
        self.make("src/core.py", original.replace("return helper(value)", "return helper(value + 10)"))
        self.make("target/generated.py", "a = 8675309\n")
        self.git("add", "src/core.py", "target/generated.py")
        self.make("src/core.py", original.replace("return helper(value)", "return helper(value + 9000)"))
        raw = self.run_cli("diff", "--base", "HEAD", "--budget", 3000).stdout
        doc = json.loads(raw)
        self.assertEqual(doc["snapshot"], "index")
        self.assertIn("value + 10", raw.decode())
        self.assertNotIn("9000", raw.decode())
        self.assertNotIn("8675309", raw.decode())
        self.assertTrue(any(row["name"] == "caller" and "caller" in row["reason"] for row in doc["symbols"]))
        edited = self.run_cli("diff", "--base", "HEAD", "--working", "--file", "src/core.py",
                              "--hops", 0).stdout
        self.assertIn("value + 9000", edited.decode())
        self.run_cli("diff", "--working", wanted=2)

    def test_packet_does_not_repeat_a_declaration_already_in_error_window(self):
        output = self.run_cli("packet", "--goal", "run_job", "--files", "src/core.py",
                              "--err", self.root / "src/duplicate.log").stdout
        report = json.loads(output)
        declarations = [row for row in report["slices"] if "def run_job" in row["code"]]
        self.assertEqual(len(declarations), 1)


    def test_packet_budget_counts_whole_payload_and_cleans_crop(self):
        self.make("big.py", "def target():\n" + ("    value = 'long but synthetic text'\n" * 220))
        for fmt in ("json", "md"):
            args = ("--goal", "target", "--files", "big.py", "--format", fmt, "--budget", 170)
            raw = self.run_cli("packet", *args, wanted=1).stdout
            self.assertLessEqual(len(raw), 680)
            self.assertIn(b"[truncated:", raw)
            self.assertEqual(raw, self.run_cli("packet", *args, wanted=1).stdout)
            if fmt == "json":
                self.assertEqual(json.loads(raw)["estimated_tokens"], (len(raw) + 3) // 4)

    def test_cache_hit_is_byte_exact_and_changed_source_invalidates(self):
        cache = self.root / "cache"
        cache.mkdir()
        opts = ("--cache-dir", cache, "--file", "src/core.py", "--name", "helper", "--hops", 0)
        one = self.run_cli("symbol", *opts).stdout
        self.assertEqual(one, self.run_cli("symbol", *opts).stdout)
        self.assertEqual(len([x for x in cache.glob("*.json")]), 1)
        original = (self.root / "src/core.py").read_text()
        self.make("src/core.py", original.replace("math.ceil", "math.floor"))
        two = self.run_cli("symbol", *opts).stdout
        self.assertNotEqual(one, two)
        self.assertEqual(len([x for x in cache.glob("*.json")]), 2)
        self.make("src/core.py", original.replace("math.ceil", "math.trunc"))
        self.run_cli("symbol", *opts, "--no-cache")
        self.assertEqual(len([x for x in cache.glob("*.json")]), 2)
        ledger = [json.loads(line) for line in (cache / "index.jsonl").read_text().splitlines()]
        self.assertEqual([row["cache_hit"] for row in ledger], [False, True, False])
        self.assertEqual(sum(row["model_calls"] for row in ledger), 0)
        self.assertTrue(all(row["raw_bytes"] and row["emitted_bytes"] for row in ledger))

    def test_bad_paths_and_absent_targets_are_usage_errors(self):
        self.make(".env", "should not reach any packet")
        self.run_cli("packet", "--goal", "do not disclose", "--files", ".env", wanted=2)
        self.run_cli("symbol", "--file", "../hidden.py", "--name", "target", wanted=2)
        self.run_cli("symbol", "--file", "src/core.py", "--name", "missing", wanted=2)
        self.run_cli("errors", "--cmd", "test-program", wanted=2)


if __name__ == "__main__":
    unittest.main()
