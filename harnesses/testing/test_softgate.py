#!/usr/bin/env python3
"""Actual SoftGate CLI qualification on original temporary synthetic inputs."""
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
CLI = ROOT / "tools/testing/softgate.py"
FIXTURE = ROOT / "fixtures/testing/softgate"


class SoftGateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "inputs"
        shutil.copytree(FIXTURE, self.root)

    def put(self, path, content):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8", newline="\n")

    def get_json(self, path):
        return json.loads((self.root / path).read_text(encoding="utf-8"))

    def put_json(self, path, value):
        self.put(path, json.dumps(value, ensure_ascii=True, sort_keys=True))

    def append(self, path, line):
        self.put(path, (self.root / path).read_text(encoding="utf-8") + "\n" + line + "\n")

    def check(self, command, policy, *args, code=0, machine=True, root=None):
        cmd = [sys.executable, "-I", "-B", str(CLI), command, "--root",
               str(root or self.root), "--policy", policy, *args]
        if machine:
            cmd.append("--json")
        result = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=15)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(result.stderr, b"")
        if not machine:
            return result.stdout
        self.assertEqual(len(result.stdout.splitlines()), 1)
        value = json.loads(result.stdout)
        self.assertEqual(value["ok"], code == 0)
        self.assertEqual(value["counts"]["findings"], len(value["findings"]))
        self.assertNotIn(str(self.temp.name).encode(), result.stdout)
        for finding in value["findings"]:
            self.assertEqual(set(finding), {"code", "path", "symbol", "message"})
        return value, result.stdout

    def codes(self, command, policy, *args, code=1):
        result, _ = self.check(command, policy, *args, code=code)
        return {f["code"] for f in result["findings"]}

    def hashes(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def test_pass_and_determinism_read_only(self):
        before = self.hashes()
        for command, policy in (
            ("check-surface", "surface-policy.json"),
            ("check-hygiene", "hygiene-policy.json"),
            ("check-artifacts", "artifact-policy.json"),
        ):
            result, raw = self.check(command, policy)
            self.assertEqual(raw, self.check(command, policy)[1])
            self.assertEqual(result["findings"], [])
            self.assertIn(b"SoftGate: pass", self.check(command, policy, machine=False))
        self.assertEqual(before, self.hashes())
        self.assertEqual(self.check("check-surface", "surface-policy.json")[0]["counts"]["symbols"], 7)
        self.assertEqual(self.check("check-artifacts", "artifact-policy.json")[0]["counts"]["verified"], 1)

    def layout_change(self, name, edit):
        file = "layout-" + name + ".json"
        value = self.get_json(file)
        edit(value)
        self.put_json(file, value)

    def layout_codes(self, code=1):
        return self.codes("check-layout", "layout-policy.json", code=code)

    def test_layout_three_contexts_and_read_only(self):
        before = self.hashes()
        result, raw = self.check("check-layout", "layout-policy.json")
        self.assertEqual(result["counts"], {"cases":3, "checked":21, "complete_cases":3,
                                          "findings":0, "passed":21, "rules":21})
        self.assertEqual(raw, self.check("check-layout", "layout-policy.json")[1])
        self.assertEqual(before, self.hashes())
        # Native negative-origin, CSS fractional coordinates, Godot centered
        # viewport, and deliberately overlapping unselected decoration pass.
        self.assertIn(b"SoftGate: pass", self.check("check-layout", "layout-policy.json", machine=False))

    def test_layout_clipping_footer_movement_and_anchor(self):
        def edit(value):
            for node in value["nodes"]:
                if node["id"] == "Footer":
                    node["rect"][1] = 610
                elif node["id"] == "Next":
                    node["rect"][0] += 12
        self.layout_change("windows", edit)
        codes = self.layout_codes()
        self.assertIn("LAYOUT_CONTAINS", codes)
        self.assertIn("LAYOUT_ANCHOR", codes)

    def test_layout_minimum_pair_gap_order_and_zero_rect(self):
        def edit(value):
            for node in value["nodes"]:
                if node["id"] == "Next":
                    node["rect"] = [-1820, 520, 2, 1]
                elif node["id"] == "Body":
                    node["rect"][3] = 490
        self.layout_change("windows", edit)
        codes = self.layout_codes()
        self.assertIn("LAYOUT_MIN_SIZE", codes)
        self.assertIn("LAYOUT_NONOVERLAP", codes)
        self.assertIn("LAYOUT_ORDER", codes)
        self.layout_change("windows", lambda v: v["nodes"][3].update(rect=[0,0,0,0]))
        self.assertIn("LAYOUT_MIN_SIZE", self.layout_codes())

    def test_layout_reported_hit_focus_visibility_and_missing_facts(self):
        def edit(value):
            node = next(n for n in value["nodes"] if n["id"] == "Next")
            node["visible"] = False
            node["enabled"] = False
            node.pop("focused")
            node["hitTarget"] = "Back"
        self.layout_change("windows", edit)
        result, _ = self.check("check-layout", "layout-policy.json", code=1)
        self.assertEqual([f["code"] for f in result["findings"]].count("LAYOUT_STATE"), 2)
        self.assertIn("LAYOUT_FACT_MISSING", {f["code"] for f in result["findings"]})
        self.assertIn("LAYOUT_HIT", {f["code"] for f in result["findings"]})

    def test_layout_missing_duplicate_incomplete(self):
        original = self.get_json("layout-windows.json")
        edits = [
            (lambda v: v.update(nodes=[n for n in v["nodes"] if n["id"] != "Next"]), "LAYOUT_MISSING"),
            (lambda v: v["nodes"].append(v["nodes"][0]), "LAYOUT_AMBIGUOUS"),
            (lambda v: v.update(complete=False), "LAYOUT_INCOMPLETE"),
        ]
        for edit, expected in edits:
            with self.subTest(expected=expected):
                self.put_json("layout-windows.json", original)
                self.layout_change("windows", edit)
                self.assertIn(expected, self.layout_codes())

    def test_layout_context_exact_mismatch_no_private_actual_value_echo(self):
        original = self.get_json("layout-browser.json")
        for change in (
            {"dpi":144}, {"scale":1}, {"theme":"Different"}, {"locale":"fr-FR"},
            {"coordinateSpace":"physical-px"}, {"viewport":[0,0,431,322]},
            {"surface":"OtherSurface"}, {"renderEngine":"PrivateMarker42"},
        ):
            self.put_json("layout-browser.json", original)
            self.layout_change("browser", lambda v: v["context"].update(change))
            result, raw = self.check("check-layout", "layout-policy.json", code=1)
            self.assertIn("LAYOUT_CONTEXT", {f["code"] for f in result["findings"]})
            self.assertNotIn(b"PrivateMarker42", raw)
            self.assertEqual(result["counts"]["checked"], 16)

    def test_layout_bad_case_id_and_ambiguous_policy(self):
        self.layout_change("godot", lambda v: v.update(caseId="WrongCase"))
        self.assertIn("LAYOUT_CONTEXT", self.layout_codes())
        policy=self.get_json("layout-policy.json")
        policy["cases"].append(policy["cases"][0])
        self.put_json("layout-policy.json", policy)
        self.assertIn("SCHEMA", self.layout_codes(2))

    def test_layout_strict_rect_and_boolean_schema(self):
        original = self.get_json("layout-godot.json")
        for rect in ([0,0,True,20], [0,0,-1,20], [0,0,1000001,20], [0,0,float("inf"),20],
                     [0,0,20], "rect"):
            self.put_json("layout-godot.json", original)
            self.layout_change("godot", lambda v: v["nodes"][0].update(rect=rect))
            self.check("check-layout", "layout-policy.json", code=2)
        self.put_json("layout-godot.json", original)
        self.layout_change("godot", lambda v: v.update(complete=1))
        self.assertIn("SCHEMA", self.layout_codes(2))

    def test_layout_unknown_fields_and_rule_limits(self):
        original = self.get_json("layout-policy.json")
        edits = (
            lambda v: v["cases"][0]["rules"][0].update(kind="unknown"),
            lambda v: v["cases"][0]["rules"].extend({"id":f"Rule{i}","kind":"state",
                "node":"Next","property":"visible","expected":True} for i in range(129)),
            lambda v: v["cases"][0]["rules"][0].update(tolerance=True),
            lambda v: v["cases"][0]["rules"][0].update(extra="not allowed"),
        )
        for edit in edits:
            self.put_json("layout-policy.json", original)
            self.layout_change("policy", edit)
            self.check("check-layout", "layout-policy.json", code=2)

    def test_layout_paths_links_and_node_limit(self):
        original=self.get_json("layout-policy.json")
        self.layout_change("policy", lambda v: v["cases"][0].update(snapshot="../escape.json"))
        self.assertIn("POLICY_PATH", self.layout_codes(2))
        self.put_json("layout-policy.json", original)
        outside=Path(self.temp.name)/"outside.json"
        outside.write_text("{}")
        os.link(outside,self.root/"linked-layout.json")
        self.layout_change("policy", lambda v: v["cases"][0].update(snapshot="linked-layout.json"))
        self.assertIn("UNSAFE_INPUT", self.layout_codes(2))
        self.put_json("layout-policy.json", original)
        self.layout_change("godot", lambda v: v.update(nodes=[{"id":f"Node{i}","rect":[0,0,10,10]} for i in range(1001)]))
        self.assertIn("SCHEMA", self.layout_codes(2))

    def test_layout_tol_boundary_and_exact_nonoverlap_gap(self):
        self.layout_change("browser", lambda v: v["nodes"][1]["rect"].__setitem__(0, 325.75))
        self.check("check-layout", "layout-policy.json")
        self.layout_change("browser", lambda v: v["nodes"][1]["rect"].__setitem__(0, 325.751))
        self.assertIn("LAYOUT_ANCHOR", self.layout_codes())
        # Edge equality at an 8-unit gap is a pass.
        self.layout_change("browser", lambda v: v["nodes"][1]["rect"].__setitem__(0, 325.5))
        self.layout_change("windows", lambda v: v["nodes"][2]["rect"].__setitem__(0, -1288))
        self.check("check-layout", "layout-policy.json")
        self.layout_change("windows", lambda v: v["nodes"][2]["rect"].__setitem__(0, -1287.75))
        self.assertIn("LAYOUT_NONOVERLAP", self.layout_codes())

    def test_surface_added_removed_changed(self):
        self.put("src/demo.py", """class Widget:
    def show(self, label, *, compact):
        return label
def paint(label, /, *, accent=None):
    return label
def new_api():
    return 1
def parser_example(parser):
    parser.add_argument("--new", "-a")
""")
        output, raw = self.check("check-surface", "surface-policy.json", code=1)
        self.assertEqual({x["code"] for x in output["findings"]},
                         {"SURFACE_ADDED", "SURFACE_REMOVED", "SURFACE_CHANGED"})
        self.assertEqual(output["counts"]["added"], 2)
        self.assertEqual(output["counts"]["removed"], 1)
        self.assertEqual(output["counts"]["changed"], 1)
        self.assertEqual(raw, self.check("check-surface", "surface-policy.json", code=1)[1])

    def test_explicit_snapshot_create_replace_and_no_default_write(self):
        snapshot = self.root / "surface.json"
        snapshot.unlink()
        self.assertEqual(self.codes("check-surface", "surface-policy.json"), {"SNAPSHOT_MISSING"})
        self.assertFalse(snapshot.exists())
        result, _ = self.check("check-surface", "surface-policy.json", "--update-snapshot")
        self.assertEqual(result["counts"]["updated"], 1)
        initial = snapshot.read_bytes()
        self.append("src/demo.py", "def added(): pass")
        self.assertIn("SURFACE_ADDED", self.codes("check-surface", "surface-policy.json"))
        self.assertEqual(snapshot.read_bytes(), initial)
        result, _ = self.check("check-surface", "surface-policy.json", "--update-snapshot")
        self.assertEqual(result["counts"]["added"], 1)
        self.assertNotEqual(snapshot.read_bytes(), initial)
        self.check("check-surface", "surface-policy.json")
        self.assertFalse(list(self.root.glob(".softgate-*")))

    def test_malformed_snapshot_and_source_preserve_existing(self):
        self.put("surface.json", '{"schema":1,"schema":1,"entries":[]}')
        old = (self.root / "surface.json").read_bytes()
        self.check("check-surface", "surface-policy.json", "--update-snapshot", code=2)
        self.assertEqual((self.root / "surface.json").read_bytes(), old)
        self.put("surface.json", (FIXTURE / "surface.json").read_text(encoding="utf-8"))
        old = (self.root / "surface.json").read_bytes()
        self.append("src/demo.py", "def secret_fixture_INVALID(")
        _, raw = self.check("check-surface", "surface-policy.json", "--update-snapshot", code=2)
        self.assertNotIn(b"secret_fixture_INVALID", raw)
        self.assertEqual(old, (self.root / "surface.json").read_bytes())
        self.assertFalse(list(self.root.glob(".softgate-*")))

    def test_snapshot_refuses_traversal_collision_and_link(self):
        policy = self.get_json("surface-policy.json")
        outside = Path(self.temp.name) / "secret.json"
        outside.write_bytes(b"outside untouched")
        for invalid in ("../secret.json", "surface-policy.json", "C:/secret.json", "src/demo.py"):
            policy["snapshot"] = invalid
            self.put_json("surface-policy.json", policy)
            self.check("check-surface", "surface-policy.json", "--update-snapshot", code=2)
        self.assertEqual(outside.read_bytes(), b"outside untouched")
        policy["snapshot"] = "hard.json"
        self.put_json("surface-policy.json", policy)
        os.link(self.root / "surface.json", self.root / "hard.json")
        old = (self.root / "hard.json").read_bytes()
        self.assertEqual(self.codes("check-surface", "surface-policy.json", "--update-snapshot", code=2), {"UNSAFE_SNAPSHOT"})
        self.assertEqual((self.root / "hard.json").read_bytes(), old)

    def test_declaration_diff_and_normalization(self):
        value = self.get_json("declared-api.json")
        value["entries"][0]["signature"] = "  fn(value:u32)->u32  "
        self.put_json("declared-api.json", value)
        self.check("check-surface", "surface-policy.json")
        value["entries"][0]["signature"] = "fn(value:u64)->PRIVATE_FIXTURE_LITERAL"
        self.put_json("declared-api.json", value)
        output, raw = self.check("check-surface", "surface-policy.json", code=1)
        self.assertEqual(output["counts"]["changed"], 1)
        self.assertNotIn(b"PRIVATE_FIXTURE_LITERAL", raw)
        self.check("check-surface", "surface-policy.json", "--update-snapshot")
        self.assertNotIn(b"PRIVATE_FIXTURE_LITERAL", (self.root / "surface.json").read_bytes())
        self.check("check-surface", "surface-policy.json")

    def test_csharp_declaration_and_python_constructor(self):
        self.put("src/Widget.cs", "public class Widget {}")
        data = self.get_json("declared-api.json")
        data["entries"].extend([
            {"path":"src/Widget.cs","kind":"symbol","symbol":"Demo.Widget","signature":"class Widget"},
            {"path":"src/Widget.cs","kind":"cli_flag","symbol":"cli:--compact","signature":"bool"},
        ])
        self.put_json("declared-api.json", data)
        self.append("src/demo.py", "class Other:\n    def __init__(self, value): pass")
        result, _ = self.check("check-surface", "surface-policy.json", code=1)
        self.assertEqual(result["counts"]["added"], 4)
        self.assertIn("Other.__init__", {x["symbol"] for x in result["findings"]})
        self.check("check-surface", "surface-policy.json", "--update-snapshot")
        self.check("check-surface", "surface-policy.json")

    def test_unsupported_auto_source_and_duplicate_export(self):
        value = self.get_json("surface-policy.json")
        value["sources"] = ["src/lib.rs"]
        self.put_json("surface-policy.json", value)
        self.assertIn("UNSUPPORTED_SOURCE", self.codes("check-surface", "surface-policy.json", code=2))
        self.put("surface-policy.json", (FIXTURE / "surface-policy.json").read_text(encoding="utf-8"))
        decl = self.get_json("declared-api.json")
        decl["entries"].append(dict(decl["entries"][0]))
        self.put_json("declared-api.json", decl)
        self.check("check-surface", "surface-policy.json", code=2)

    def test_hygiene_literals_aliases_sinks_and_missing_tests(self):
        self.append("src/demo.py", "import urllib.request as u\nfrom pathlib import Path as P\n"
                    "from requests import get as fetch\nu.urlopen('https://invalid.example')\n"
                    "fetch('https://invalid.example')\nP('ignored').write_text('PRIVATE_FIXTURE_LITERAL')")
        self.append("src/lib.rs", "// FORBIDDEN_MARKER PRIVATE_FIXTURE_LITERAL")
        (self.root / "tests/demo_test.py").unlink()
        result, raw = self.check("check-hygiene", "hygiene-policy.json", code=1)
        self.assertEqual({f["code"] for f in result["findings"]},
                         {"NETWORK_SINK", "IO_SINK", "FORBIDDEN_PATTERN", "MISSING_TEST"})
        self.assertNotIn(b"PRIVATE_FIXTURE_LITERAL", raw)
        self.assertNotIn(b"https://invalid.example", raw)
        self.assertEqual(raw, self.check("check-hygiene", "hygiene-policy.json", code=1)[1])

    def test_hygiene_ignored_unselected_source_and_no_ast_nonpython(self):
        self.put("unselected.py", "import requests\nrequests.get('https://invalid.example')\nFORBIDDEN_MARKER")
        self.append("src/lib.rs", "// requests.get('not a Python call')")
        self.check("check-hygiene", "hygiene-policy.json")
        value = self.get_json("hygiene-policy.json")
        value["forbidden"] = []
        self.put_json("hygiene-policy.json", value)
        self.check("check-hygiene", "hygiene-policy.json", code=2)

    def test_hygiene_other_languages_and_required_mapping(self):
        value = self.get_json("hygiene-policy.json")
        for ext in ("cs", "ts"):
            name = f"src/demo.{ext}"
            self.put(name, "// FORBIDDEN_MARKER\n")
            value["sources"].append(name)
        value["tests"] = []
        self.put_json("hygiene-policy.json", value)
        result, _ = self.check("check-hygiene", "hygiene-policy.json", code=1)
        self.assertEqual(result["counts"]["literal_only_sources"], 3)
        self.assertEqual({f["code"] for f in result["findings"]}, {"FORBIDDEN_PATTERN", "MISSING_TEST_MAPPING"})

    def test_hygiene_malformed_rule_and_empty_test(self):
        self.put("tests/demo_test.py", "")
        self.assertIn("EMPTY_TEST", self.codes("check-hygiene", "hygiene-policy.json"))
        data = self.get_json("hygiene-policy.json")
        data["forbidden"][0]["regex"] = "(a+)+$"
        self.put_json("hygiene-policy.json", data)
        self.check("check-hygiene", "hygiene-policy.json", code=2)

    def test_artifact_hash_size_missing_layout_and_unlisted(self):
        self.put("staged/sample.txt", "x" * len((self.root / "staged/sample.txt").read_bytes()))
        self.assertIn("HASH_MISMATCH", self.codes("check-artifacts", "artifact-policy.json"))
        self.put("staged/sample.txt", "x")
        self.assertIn("SIZE_MISMATCH", self.codes("check-artifacts", "artifact-policy.json"))
        (self.root / "staged/sample.txt").unlink()
        self.put("staged/extra.txt", "extra")
        self.assertEqual(self.codes("check-artifacts", "artifact-policy.json"),
                         {"REQUIRED_MISSING", "MISSING_ARTIFACT", "UNLISTED_ARTIFACT"})

    def test_artifact_allow_unlisted_and_missing_required_manifest(self):
        self.put("staged/extra.txt", "extra")
        self.assertIn("UNLISTED_ARTIFACT", self.codes("check-artifacts", "artifact-policy.json"))
        data = self.get_json("artifact-policy.json")
        data["allow_unlisted"] = True
        self.put_json("artifact-policy.json", data)
        self.check("check-artifacts", "artifact-policy.json")
        data["required"].append("extra.txt")
        self.put_json("artifact-policy.json", data)
        self.assertEqual(self.codes("check-artifacts", "artifact-policy.json"), {"REQUIRED_UNLISTED"})

    def test_artifact_traversal_duplicates_and_unknown_manifest_fields(self):
        data = self.get_json("artifact-manifest.json")
        row = data["artifacts"][0]
        data["artifacts"] += [{**row, "path": x} for x in (
            "../secret.txt", "C:/secret", "file:ads", "COM1", "//server/share", "SAMPLE.txt")]
        self.put_json("artifact-manifest.json", data)
        result, raw = self.check("check-artifacts", "artifact-policy.json", code=1)
        self.assertEqual({f["code"] for f in result["findings"]}, {"UNSAFE_ARTIFACT", "DUP_ARTIFACT"})
        self.assertNotIn(b"secret.txt", raw)
        data["extra"] = "unknown"
        self.put_json("artifact-manifest.json", data)
        self.check("check-artifacts", "artifact-policy.json", code=2)

    def test_hardlink_and_special_rejected_even_allow_unlisted(self):
        value = self.get_json("artifact-policy.json")
        value["allow_unlisted"] = True
        self.put_json("artifact-policy.json", value)
        os.link(self.root / "staged/sample.txt", self.root / "staged/hard.txt")
        self.assertIn("UNSAFE_ARTIFACT", self.codes("check-artifacts", "artifact-policy.json"))

    def test_symlink_artifact_and_snapshot(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (outside / "surface.json").write_bytes(b"untouched")
        try:
            (self.root / "staged/escape").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Symbolic link privilege unavailable")
        self.assertIn("UNSAFE_ARTIFACT", self.codes("check-artifacts", "artifact-policy.json"))
        self.layout_change("policy", lambda v: v["cases"][0].update(snapshot="staged/escape/surface.json"))
        self.assertIn("UNSAFE_INPUT", self.layout_codes(2))
        (self.root / "surface.json").unlink()
        (self.root / "surface.json").symlink_to(outside / "surface.json")
        self.check("check-surface", "surface-policy.json", "--update-snapshot", code=2)
        self.assertEqual((outside / "surface.json").read_bytes(), b"untouched")

    @unittest.skipUnless(os.name == "nt", "Windows junction only")
    def test_windows_junction_artifact_and_snapshot_parent(self):
        import _winapi
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        j = self.root / "staged/junction"
        _winapi.CreateJunction(str(outside), str(j))
        try:
            self.assertIn("UNSAFE_ARTIFACT", self.codes("check-artifacts", "artifact-policy.json"))
            self.layout_change("policy", lambda v: v["cases"][0].update(snapshot="staged/junction/layout.json"))
            self.assertIn("UNSAFE_INPUT", self.layout_codes(2))
            value = self.get_json("surface-policy.json")
            value["snapshot"] = "staged/junction/surface.json"
            self.put_json("surface-policy.json", value)
            self.check("check-surface", "surface-policy.json", "--update-snapshot", code=2)
            self.assertFalse((outside / "surface.json").exists())
        finally:
            j.rmdir()

    @unittest.skipUnless(hasattr(os,"mkfifo"), "FIFO unavailable")
    def test_fifo_artifact_not_opened(self):
        os.mkfifo(self.root / "staged/fifo")
        self.assertIn("UNSAFE_ARTIFACT", self.codes("check-artifacts", "artifact-policy.json"))

    def test_json_misuse_help_parse_error(self):
        for args in ([], ["unknown"], ["check-hygiene", "--root", "C:/private", "--bad"]):
            result = subprocess.run([sys.executable, "-I", "-B", str(CLI), "--json", *args],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stderr, b"")
            self.assertNotIn(b"C:/private", result.stdout)
            self.assertFalse(json.loads(result.stdout)["ok"])
        result = subprocess.run([sys.executable, "-I", "-B", str(CLI), "--json", "--help"],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b"")
        self.assertIn("help", json.loads(result.stdout))
        result = subprocess.run([sys.executable, "-I", "-B", str(CLI), "check-layout", "--help", "--json"],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, b"")
        self.assertIn("help", json.loads(result.stdout))
        self.put("layout-policy.json", '{"schema":1,"schema":1}')
        self.check("check-layout", "layout-policy.json", code=2)
        self.put("hygiene-policy.json", '{"schema":1,"schema":1}')
        self.check("check-hygiene", "hygiene-policy.json", code=2)
        self.check("check-artifacts", "missing.json", code=2)

    def test_missing_reviewed_helper_json_error(self):
        target = Path(self.temp.name) / "standalone/tools/testing/softgate.py"
        target.parent.mkdir(parents=True)
        shutil.copyfile(CLI, target)
        result = subprocess.run([sys.executable, "-I", "-B", str(target), "--json", "--help"],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, b"")
        self.assertEqual(json.loads(result.stdout)["findings"][0]["code"], "TOOL_DEPENDENCY")

    def test_checked_in_examples_read_only(self):
        for command, policy in (("check-surface", "surface-policy.json"),
                                ("check-hygiene", "hygiene-policy.json"),
                                ("check-artifacts", "artifact-policy.json"),
                                ("check-layout", "layout-policy.json")):
            self.check(command, policy, root=FIXTURE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
