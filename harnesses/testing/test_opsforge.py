#!/usr/bin/env python3
"""OpsForge actual-entrypoint regression suite using only synthetic fixtures."""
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
CLI = ROOT / "tools/testing/opsforge.py"
FIXTURE = ROOT / "fixtures/testing/opsforge"


class OpsForgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "inputs"
        shutil.copytree(FIXTURE, self.root)

    def put(self, path, content):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")

    def data(self, path):
        return json.loads((self.root / path).read_text(encoding="utf-8"))

    def write(self, path, value):
        self.put(path, json.dumps(value, ensure_ascii=True, sort_keys=True))

    def invoke(self, *args, code=0, machine=True, root=True):
        command = [sys.executable, "-I", "-B", str(CLI), *args]
        if root:
            command += ["--root", str(self.root)]
        if machine:
            command += ["--json"]
        result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, timeout=15)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(result.stderr, b"")
        if not machine:
            return result.stdout
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertNotIn(str(self.temp.name).encode(), result.stdout)
        value = json.loads(result.stdout)
        self.assertEqual(value["ok"], code == 0)
        self.assertEqual(len(value["findings"]), value["counts"]["findings"])
        for row in value["findings"]:
            self.assertEqual(set(row), {"code", "path", "line", "rule", "message"})
        return value, result.stdout

    def impact(self, code=0):
        return self.invoke("impact", "--policy", "impact-policy.json", "--diff", "changes.diff", code=code)

    def audit(self, code=0):
        return self.invoke("diff-audit", "--policy", "audit-policy.json", "--diff", "changes.diff", code=code)

    def minimize(self, name="trace.json", code=0):
        return self.invoke("minimize", "--fixture", name, code=code)

    def append(self, ledger="ledger.json", entry="entry.json", code=0):
        return self.invoke("ledger", "append", "--ledger", ledger, "--entry", entry, code=code)

    def query(self, *args, ledger="ledger.json", code=0):
        return self.invoke("ledger", "query", "--ledger", ledger, *args, code=code)

    def hashes(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def test_examples_read_only_repeatable(self):
        before = self.hashes()
        for run in (self.impact, self.audit, self.minimize, self.query):
            value, raw = run()
            self.assertTrue(value["ok"])
            self.assertEqual(raw, run()[1])
        result, _ = self.impact()
        self.assertEqual(result["counts"]["files"], 2)
        self.assertEqual(result["affected_tests"], ["tests/test_demo.py"])
        self.assertEqual(result["references"], [{"path":"config/scene.tscn","references":"src/demo.py"}])
        self.assertIn(b"opsforge: pass", self.invoke("impact","--policy","impact-policy.json","--diff","changes.diff",machine=False))
        self.assertEqual(before, self.hashes())

    def test_block_diff_explicit_identity_read_only(self):
        self.put("before.md", "## [A] Export\nOLD_CANARY\n\n## [B] Restore\nSame\n\n## [C] Legacy\nDelete\n")
        self.put("after.md", "## [B] Restore\nSame\n\n## [A] Export\nNEW_CANARY\n\n## [D] Preview\nAdd\n")
        before = self.hashes()
        args = ("block-diff", "--before", "before.md", "--after", "after.md")
        value, raw = self.invoke(*args)
        self.assertEqual(value["blocks"], {
            "format_version": 1, "inserted": ["D"], "deleted": ["C"],
            "changed": ["A"], "unchanged": ["B"], "rank_changed": ["B", "A"],
            "relative_order_changed": True})
        self.assertNotIn(b"CANARY", raw)
        self.assertEqual(raw, self.invoke(*args)[1])
        self.assertIn(b"opsforge: pass", self.invoke(*args, machine=False))
        self.assertEqual(before, self.hashes())

    def test_block_diff_no_false_reorder_and_fences(self):
        self.put("before.md", "## [A] Title\n```md\n## Example\n```\n\n## [B] Keep\nBody\n")
        self.put("after.md", "## [C] Insert\n\n## [A] Title\n```md\n## Example\n```\n\n## [B] Keep\nBody\n")
        path = self.root / "after.md"
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        value, _ = self.invoke("block-diff", "--before", "before.md", "--after", "after.md")
        self.assertEqual(value["blocks"]["unchanged"], ["A", "B"])
        self.assertFalse(value["blocks"]["relative_order_changed"])
        self.assertEqual(value["blocks"]["rank_changed"], [])
        self.assertEqual(value["blocks"]["inserted"], ["C"])

    def test_block_diff_invalid_or_ambiguous_inputs(self):
        self.put("before.md", "## [A] Approved\nText\n")
        for bad in ("", "Unmarked preamble\n## [A] Title\n",
                    "## Unmarked\n", "## [A] One\n## [A] Two\n",
                    "## [A] One\n## [a] Two\n", "## [a] Case change\n",
                    "## [A] Title\n## Unmarked\n", "## [A] Title\n```\n",
                    "## [A] Title\nHeading\n---\n", "## [A] Title\n# Missing\n"):
            with self.subTest(bad=bad):
                self.put("after.md", bad)
                before = self.hashes()
                value, _ = self.invoke("block-diff", "--before", "before.md",
                                       "--after", "after.md", code=2)
                self.assertNotIn("blocks", value)
                self.assertEqual(before, self.hashes())
        self.invoke("block-diff", "--before", "before.md", "--after", "../outside.md", code=2)
        self.invoke("block-diff", "--before", "before.md", "--after", "before.md", code=2)

    def test_impact_unmapped_missing_refs_tests_and_target(self):
        data = self.data("impact-policy.json")
        data["reference_files"].append("config/missing.json")
        data["test_map"] = []
        self.write("impact-policy.json", data)
        (self.root / "src/demo.py").unlink()
        result, raw = self.impact(code=1)
        self.assertEqual({f["code"] for f in result["findings"]},
                         {"UNMAPPED_CHANGE","MISSING_REFERENCE","CHANGE_NOT_PRESENT"})
        self.assertEqual(raw, self.impact(code=1)[1])
        data["test_map"] = [{"source":"src/demo.py","tests":["tests/missing.py"]}]
        self.write("impact-policy.json", data)
        result, _ = self.impact(code=1)
        self.assertIn("MISSING_TEST", {f["code"] for f in result["findings"]})

    def test_reference_exact_tokens_not_substrings(self):
        self.put("config/scene.tscn", '"src/demo.py.bak" "x/src/demo.py" "res://src/demo.py"')
        self.assertEqual(self.impact()[0]["counts"]["reverse_matches"], 1)
        self.put("config/scene.tscn", '"src/demo.py.bak" "x/src/demo.py"')
        self.assertEqual(self.impact()[0]["counts"]["reverse_matches"], 0)

    def test_audit_scope_limits_added_only_and_missing_tests(self):
        policy = self.data("audit-policy.json")
        policy.update(allowed_paths=["tests/"],max_files=0,max_hunk_lines=1,max_added=0,max_deleted=0)
        self.write("audit-policy.json", policy)
        self.put("changes.diff", """diff --git a/src/demo.py b/src/demo.py
--- a/src/demo.py
+++ b/src/demo.py
@@ -1 +1 @@
-FORBIDDEN_MARKER old secret
+FORBIDDEN_MARKER PRIVATE_FIXTURE_LITERAL
""")
        value, raw = self.audit(code=1)
        self.assertEqual({f["code"] for f in value["findings"]},
                         {"SCOPE_CREEP","FILE_LIMIT","OVERSIZED_HUNK","ADDED_LIMIT","DELETED_LIMIT",
                          "FORBIDDEN_ADDITION","MISSING_TEST_CHANGE"})
        self.assertNotIn(b"PRIVATE_FIXTURE_LITERAL",raw)
        self.assertEqual(sum(f["code"]=="FORBIDDEN_ADDITION" for f in value["findings"]),1)
        self.put("changes.diff", """diff --git a/src/demo.py b/src/demo.py
--- a/src/demo.py
+++ b/src/demo.py
@@ -1 +1 @@
-FORBIDDEN_MARKER old
+clean
""")
        result, _ = self.audit(code=1)
        self.assertNotIn("FORBIDDEN_ADDITION", {f["code"] for f in result["findings"]})

    def test_added_deleted_and_no_newline_markers(self):
        self.put("src/new.py","new")
        self.put("changes.diff", """diff --git a/src/new.py b/src/new.py
new file mode 100644
index 0000000..abcdef1
--- /dev/null
+++ b/src/new.py
@@ -0,0 +1 @@
+new
\\ No newline at end of file
diff --git a/src/old.py b/src/old.py
deleted file mode 100644
index abcdef1..0000000
--- a/src/old.py
+++ /dev/null
@@ -1 +0,0 @@
-old
\\ No newline at end of file
""")
        policy = self.data("audit-policy.json")
        policy["test_map"] = [{"source":"src/new.py","tests":[]},{"source":"src/old.py","tests":[]}]
        self.write("audit-policy.json",policy)
        value,_=self.audit()
        self.assertEqual([x["status"] for x in value["changes"]],["added","deleted"])
        self.assertEqual(value["counts"]["added"],1)
        self.assertEqual(value["counts"]["deleted"],1)

    def test_malformed_diff_rejected(self):
        for diff in (
            "diff --git a/src/demo.py b/src/demo.py\nBinary files differ\n",
            "diff --git a/src/demo.py b/src/new.py\nsimilarity index 100%\nrename from src/demo.py\nrename to src/new.py\n",
            "diff --git a/src/demo.py b/src/demo.py\n--- a/src/demo.py\n+++ b/src/demo.py\n@@ -1,2 +1,2 @@\n-old\n+new\n",
            'diff --git "a/src/a b.py" "b/src/a b.py"\n',
            "diff --git a/src/demo.py b/src/demo.py\nold mode 100644\nnew mode 100755\n",
            "diff --git a/src/demo.py b/src/demo.py\nindex 1234567..abcdef1 120000\n--- a/src/demo.py\n+++ b/src/demo.py\n@@ -1 +1 @@\n-old\n+new\n",
            "diff --git a/src/demo.py b/src/demo.py\n--- a/src/demo.py\n+++ b/src/demo.py\n@@ -1 +1 @@\n-old\n+new",
        ):
            self.put("changes.diff",diff)
            self.audit(code=2)

    def test_unsafe_and_duplicate_diff_paths(self):
        for path in ("../private.txt","C:/private","CON.txt","file:stream"):
            self.put("changes.diff",f"diff --git a/{path} b/{path}\n")
            _,raw=self.audit(code=2)
            self.assertNotIn(b"private",raw)
        self.put("changes.diff", (FIXTURE/"changes.diff").read_text(encoding="utf-8")*2)
        self.audit(code=2)

    def test_empty_diff_and_malformed_policy(self):
        self.put("changes.diff","")
        self.assertEqual(self.audit()[0]["counts"]["files"],0)
        self.put("audit-policy.json",'{"schema":1,"schema":1}')
        self.audit(code=2)

    def test_actual_git_unified_diff_from_synthetic_repository(self):
        # Test harness generates a real canonical input; CLI never runs git.
        env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=str(Path(self.temp.name)/"empty-config"),
                   GIT_TERMINAL_PROMPT="0")
        Path(env["GIT_CONFIG_GLOBAL"]).write_bytes(b"")
        def git(*args):
            return subprocess.run(["git","-C",str(self.root),*args],env=env,check=True,capture_output=True,timeout=15).stdout
        git("init","--template=")
        self.put("src/demo.py","def value():\n    return 1\n")
        self.put("tests/test_demo.py","EXPECTED = 1\n")
        git("add","--","src/demo.py","tests/test_demo.py")
        self.put("src/demo.py","def value():\n    return 2\n")
        self.put("tests/test_demo.py","EXPECTED = 2\n")
        diff=git("diff","--no-ext-diff","--no-textconv","--no-renames","--src-prefix=a/","--dst-prefix=b/","--")
        (self.root/"changes.diff").write_bytes(diff)
        self.assertEqual(self.audit()[0]["counts"]["files"],2)
        self.assertEqual(self.impact()[0]["counts"]["reverse_matches"],1)

    def test_minimize_subsequence_and_retained_order(self):
        value,raw=self.minimize()
        self.assertEqual(value["repro"]["events"],[{"kind":"start","value":1},{"kind":"failure","value":3}])
        self.assertEqual(value["minimality"],"single-event deletion")
        self.assertEqual(raw,self.minimize()[1])
        self.write("reduced.json",value["repro"])
        second,_=self.minimize("reduced.json")
        self.assertEqual(second["repro"],value["repro"])
        self.assertEqual(second["counts"]["accepted_reductions"],0)

    def test_minimize_count_strict_type_and_nonrepro(self):
        value={"schema":1,"events":[{"x":True},{"x":1},{"x":1},{"x":"1"},{"x":0}],
               "predicate":{"kind":"count_at_least","field":"x","value":1,"count":2}}
        self.write("trace.json",value)
        self.assertEqual(self.minimize()[0]["repro"]["events"],[{"x":1},{"x":1}])
        value["predicate"]["count"]=3
        self.write("trace.json",value)
        result,_=self.minimize(code=1)
        self.assertEqual(result["findings"][0]["code"],"NOT_REPRODUCING")
        self.assertNotIn("repro",result)

    def test_minimize_seed_boundary(self):
        result,_=self.minimize("seed.json")
        self.assertEqual(result["repro"]["seed"],12)
        data=self.data("seed.json")
        data["predicate"]["threshold"]=1235
        self.write("seed.json",data)
        self.assertEqual(self.minimize("seed.json",code=1)[0]["findings"][0]["code"],"NOT_REPRODUCING")
        data["predicate"]["threshold"]=0
        self.write("seed.json",data)
        self.assertEqual(self.minimize("seed.json")[0]["repro"]["seed"],0)

    def test_minimize_malformed_and_bounded_input(self):
        value=self.data("trace.json")
        value["events"]=[{"kind":"x"}]*257
        self.write("trace.json",value)
        self.minimize(code=2)
        value=self.data("seed.json")
        value["seed"]=True
        self.write("seed.json",value)
        self.minimize("seed.json",code=2)
        self.write("trace.json",{"schema":1,"events":[{"x":1}],"predicate":{"kind":"command","field":"x"}})
        self.minimize(code=2)

    def test_ledger_append_query_idempotent_and_conflict(self):
        value,_=self.append()
        self.assertEqual(value["counts"]["appended"],1)
        before=(self.root/"ledger.json").read_bytes()
        self.assertEqual(self.append()[0]["counts"]["unchanged"],1)
        self.assertEqual(before,(self.root/"ledger.json").read_bytes())
        value,raw=self.query("--key","sample-regression","--status","fixed","--label","verified")
        self.assertEqual([x["id"] for x in value["entries"]],["R-002"])
        self.assertEqual(raw,self.query("--key","sample-regression","--status","fixed","--label","verified")[1])
        self.assertEqual(self.query("--limit","1")[0]["counts"]["matches"],2)
        entry=self.data("entry.json")
        entry["status"]="open"
        self.write("entry.json",entry)
        self.assertEqual(self.append(code=1)[0]["findings"][0]["code"],"DUPLICATE_ID")
        self.assertEqual(before,(self.root/"ledger.json").read_bytes())
        self.assertFalse(list(self.root.glob(".opsforge-*")))
        self.assertFalse((self.root/"ledger.json.lock").exists())

    def test_ledger_creation_query_missing_and_busy(self):
        self.assertEqual(self.query(ledger="new.json",code=2)[0]["findings"][0]["code"],"LEDGER_MISSING")
        self.assertEqual(self.append(ledger="new.json")[0]["counts"]["appended"],1)
        self.assertEqual(self.query(ledger="new.json")[0]["counts"]["entries"],1)
        self.put("ledger.json.lock","existing writer")
        before=(self.root/"ledger.json").read_bytes()
        self.assertEqual(self.append(code=2)[0]["findings"][0]["code"],"LEDGER_BUSY")
        self.assertEqual((self.root/"ledger.json.lock").read_text(encoding="utf-8"),"existing writer")
        self.assertEqual(before,(self.root/"ledger.json").read_bytes())

    def test_ledger_malformed_duplicate_and_limit(self):
        data=self.data("ledger.json")
        data["entries"].append(dict(data["entries"][0]))
        self.write("ledger.json",data)
        original=(self.root/"ledger.json").read_bytes()
        self.append(code=2)
        self.assertEqual(original,(self.root/"ledger.json").read_bytes())
        self.assertFalse((self.root/"ledger.json.lock").exists())
        self.query(code=2)
        data["entries"]=[{"id":f"N-{i}","key":"sample","date":"2026-12-23","status":"open","labels":[]} for i in range(500)]
        self.write("ledger.json",data)
        self.append(code=2)
        self.assertEqual(self.query("--limit","1")[0]["counts"]["matches"],500)
        self.query("--limit","501",code=2)

    def test_ledger_malformed_entry_and_no_collision(self):
        entry=self.data("entry.json")
        entry["date"]="2026-02-30"
        self.write("entry.json",entry)
        before=(self.root/"ledger.json").read_bytes()
        self.append(code=2)
        self.assertEqual(before,(self.root/"ledger.json").read_bytes())
        self.append(ledger="entry.json",code=2)
        self.append(ledger="../private.json",code=2)

    def test_concurrent_append_cooperative_lock(self):
        entry=self.data("entry.json")
        entry["id"]="R-003"
        self.write("entry2.json",entry)
        base=[sys.executable,"-I","-B",str(CLI),"ledger","append","--root",str(self.root),"--ledger","ledger.json","--json","--entry"]
        children=[subprocess.Popen(base+[name],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for name in ("entry.json","entry2.json")]
        try:
            for child in children:
                out,err=child.communicate(timeout=15)
                self.assertEqual(err,b"")
                self.assertIn(child.returncode,(0,2))
                if child.returncode == 2:
                    self.assertEqual(json.loads(out)["findings"][0]["code"],"LEDGER_BUSY")
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=3)
        self.append()
        self.append(entry="entry2.json")
        self.assertEqual(self.query()[0]["counts"]["entries"],3)
        self.assertFalse((self.root/"ledger.json.lock").exists())

    def test_hardlink_diff_and_ledger(self):
        os.link(self.root/"changes.diff",self.root/"linked.diff")
        self.invoke("impact","--policy","impact-policy.json","--diff","linked.diff",code=2)
        os.link(self.root/"ledger.json",self.root/"linked.json")
        self.append(ledger="linked.json",code=2)
        self.assertFalse((self.root/"linked.json.lock").exists())

    def test_symlink_reference_and_ledger(self):
        outside=Path(self.temp.name)/"outside"
        outside.mkdir()
        (outside/"ledger.json").write_bytes(b"outside unchanged")
        try:
            (self.root/"escape").symlink_to(outside,target_is_directory=True)
        except OSError:
            self.skipTest("Symbolic link privilege unavailable")
        policy=self.data("impact-policy.json")
        policy["reference_files"].append("escape/ledger.json")
        self.write("impact-policy.json",policy)
        self.assertIn("UNSAFE_TARGET",{f["code"] for f in self.impact(code=1)[0]["findings"]})
        self.append(ledger="escape/ledger.json",code=2)
        self.assertEqual((outside/"ledger.json").read_bytes(),b"outside unchanged")

    @unittest.skipUnless(os.name=="nt","Windows junction only")
    def test_windows_junction_ledger_parent(self):
        import _winapi
        outside=Path(self.temp.name)/"outside"
        outside.mkdir()
        junction=self.root/"escape"
        _winapi.CreateJunction(str(outside),str(junction))
        try:
            self.append(ledger="escape/ledger.json",code=2)
            self.assertEqual(list(outside.iterdir()),[])
        finally:
            junction.rmdir()

    @unittest.skipUnless(hasattr(os,"mkfifo"),"FIFO unavailable")
    def test_fifo_input_never_opened(self):
        os.mkfifo(self.root/"fifo.json")
        self.append(entry="fifo.json",code=2)

    def test_json_misuse_help_errors(self):
        for args in ((),("unknown",),("ledger",),("impact","--invalid","C:/private")):
            _,raw=self.invoke(*args,code=2,root=False)
            self.assertNotIn(b"C:/private",raw)
        result,_=self.invoke("ledger","append","--help",root=False)
        self.assertIn("help",result)
        self.invoke("minimize","--fixture","missing.json",code=2)

    def test_missing_reviewed_dependency_json_error(self):
        target=Path(self.temp.name)/"standalone/tools/testing/opsforge.py"
        target.parent.mkdir(parents=True)
        shutil.copyfile(CLI,target)
        result=subprocess.run([sys.executable,"-I","-B",str(target),"--json","--help"],
                              capture_output=True,timeout=10)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stderr,b"")
        finding=json.loads(result.stdout)["findings"][0]
        self.assertEqual(finding["code"],"TOOL_DEPENDENCY")
        self.assertEqual(set(finding),{"code","path","line","rule","message"})

    def test_checked_in_fixture_read_only_examples(self):
        for command, args in (
            ("impact",["--policy","impact-policy.json","--diff","changes.diff"]),
            ("diff-audit",["--policy","audit-policy.json","--diff","changes.diff"]),
            ("minimize",["--fixture","trace.json"]),
            ("ledger",["query","--ledger","ledger.json"]),
        ):
            run=subprocess.run([sys.executable,"-I","-B",str(CLI),command,*args,"--root",str(FIXTURE),"--json"],
                               capture_output=True,timeout=15)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            self.assertEqual(run.stderr,b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)
