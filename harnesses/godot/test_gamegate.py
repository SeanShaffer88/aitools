#!/usr/bin/env python3
"""Exercise gamegate via its actual CLI with independent temp fixtures."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[2] / "tools" / "godot" / "gamegate.py"
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "godot" / "gamegate"


class GamegateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "inputs"
        self.root.mkdir()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")

    def invoke(self, *args, code=0, machine=True, root=True):
        command = [sys.executable, "-B", str(CLI), *args]
        if root:
            command.extend(["--root", str(self.root)])
        if machine:
            command.append("--json")
        result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, timeout=10)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(result.stderr, b"")
        if not machine:
            return result.stdout
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertNotIn(str(self.temp.name).encode(), result.stdout)
        parsed = json.loads(result.stdout)
        self.assertEqual(parsed["status"], {0: "pass", 1: "fail", 2: "error"}[code])
        self.assertEqual(parsed["counts"]["findings"], len(parsed["findings"]))
        for finding in parsed["findings"]:
            self.assertEqual(set(finding), {"file", "line", "node", "code", "message"})
        return parsed, result.stdout

    def project(self):
        self.write("project.godot", "config_version=5\n")
        self.write("texture.txt", "inert content\n")
        self.write("room.tscn", '[gd_scene load_steps=3 format=3]\n'
                   '[ext_resource type="Texture2D" path="res://texture.txt" id="1_a"]\n'
                   '[sub_resource type="Resource" id="Resource_a"]\n'
                   '[node name="Room" type="Node2D" node_paths=PackedStringArray("target", "other")]\n'
                   'script = ExtResource("1_a")\n'
                   'metadata/note = "ExtResource(\\"not_a_reference\\")" ; ExtResource("ignore")\n'
                   '[node name="Marker" type="Node2D" parent="."]\n'
                   'metadata/value = SubResource("Resource_a")\n')

    def manifest(self, rows=None):
        if rows is None:
            content = b"synthetic artifact\n"
            (self.root / "build.txt").write_bytes(content)
            rows = [{"path": "build.txt", "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}]
        self.write("manifest.json", json.dumps({"schema": 1, "artifacts": rows}))
        return rows

    def fixture(self):
        data = json.loads((FIXTURES / "combat.json").read_text(encoding="utf-8"))
        self.write("combat.json", json.dumps(data))
        return data

    def test_scene_pass_deterministic(self):
        self.project()
        (self.root / ".godot").mkdir()
        self.write(".godot/cache.tscn", "not a real scene")
        a, raw = self.invoke("check-scenes")
        self.assertEqual(a["counts"]["nodes"], 2)
        self.assertEqual(a["counts"]["external_refs"], 1)
        self.assertEqual(raw, self.invoke("check-scenes")[1])
        self.assertIn(b"gamegate: pass", self.invoke("check-scenes", machine=False))

    def test_scene_findings(self):
        self.project()
        self.write("room.tscn", '[gd_scene format=3]\n'
                   '[ext_resource type="Texture2D" path="res://missing.png" id="1"]\n'
                   '[ext_resource type="Texture2D" path="res://../secret.txt" id="1"]\n'
                   '[node name="Root" type="Node"]\n'
                   '[node name="Child" type="Node" parent="Missing"]\n'
                   '[node name="Child" type="Node" parent="Missing"]\n'
                   'texture = ExtResource("unknown")\n')
        a, raw = self.invoke("check-scenes", code=1)
        self.assertEqual({f["code"] for f in a["findings"]},
                         {"MISSING_RESOURCE", "UNSAFE_RESOURCE", "DUP_RESOURCE_ID", "UNKNOWN_PARENT",
                          "DUP_NODE_PATH", "UNKNOWN_RESOURCE_ID"})
        self.assertEqual(raw, self.invoke("check-scenes", code=1)[1])

    def test_empty_project_and_bad_scene(self):
        self.invoke("check-scenes", code=2)
        self.write("project.godot", "config_version=5\n")
        self.assertEqual(self.invoke("check-scenes", code=1)[0]["findings"][0]["code"], "NO_SCENES")
        self.write("bad.tscn", '[gd_scene format=3]\n[node name="unterminated]\n')
        self.assertEqual(self.invoke("check-scenes", code=2)[0]["findings"][0]["code"], "SCENE_HEADER")

    def test_scene_missing_roots_and_subresource_id(self):
        self.write("project.godot", "config_version=5\n")
        self.write("bad.tscn", '[gd_scene format=3]\n[sub_resource type="Resource" id="x"]\n'
                   '[sub_resource type="Resource" id="x"]\nmetadata/test=SubResource("no")\n')
        found, _ = self.invoke("check-scenes", code=1)
        self.assertEqual({x["code"] for x in found["findings"]}, {"DUP_RESOURCE_ID", "NO_ROOT", "UNKNOWN_RESOURCE_ID"})

    def test_resource_file_and_utf8_error(self):
        self.project()
        self.write("thing.tres", '[gd_resource type="Resource" format=3]\n[resource]\n')
        self.assertEqual(self.invoke("check-scenes")[0]["counts"]["files"], 2)
        (self.root / "thing.tres").write_bytes(b"\xff")
        self.assertEqual(self.invoke("check-scenes", code=2)[0]["findings"][0]["code"], "UTF8")

    def test_combat_fixture_and_repeat(self):
        self.fixture()
        a, raw = self.invoke("sim-combat", "--fixture", "combat.json")
        self.assertEqual(a["counts"]["rounds"], 2)
        self.assertEqual(a["counts"]["actions"], 3)
        self.assertEqual(a["outcome"], {"winner":"A","rounds":2,"remaining_hp":{"azure":7,"ember":0}})
        self.assertEqual(raw, self.invoke("sim-combat", "--fixture", "combat.json")[1])

    def test_combat_expectations_and_bound(self):
        data = self.fixture()
        data["expected"]["winner"] = "B"
        data["expected"]["rounds"] = 1
        data["expected"]["remaining_hp"]["azure"] = 0
        self.write("combat.json", json.dumps(data))
        a, _ = self.invoke("sim-combat", "--fixture", "combat.json", code=1)
        self.assertEqual({f["code"] for f in a["findings"]}, {"EXPECTED_WINNER", "EXPECTED_ROUNDS", "EXPECTED_HP"})
        data["max_rounds"] = 0
        self.write("combat.json", json.dumps(data))
        self.invoke("sim-combat", "--fixture", "combat.json", code=2)

    def test_combat_draw_and_boolean_rejection(self):
        data = self.fixture()
        data["max_rounds"] = 1
        data["expected"] = {"winner": "draw", "rounds": 1, "remaining_hp": {"azure": 7, "ember": 2}}
        self.write("combat.json", json.dumps(data))
        self.invoke("sim-combat", "--fixture", "combat.json")
        data["actors"][0]["hp"] = True
        self.write("combat.json", json.dumps(data))
        self.invoke("sim-combat", "--fixture", "combat.json", code=2)

    def test_build_pass_and_corruption(self):
        self.manifest()
        first, raw = self.invoke("verify-build", "--manifest", "manifest.json")
        self.assertEqual(first["counts"]["verified"], 1)
        self.assertEqual(raw, self.invoke("verify-build", "--manifest", "manifest.json")[1])
        (self.root / "build.txt").write_bytes(b"corrupt")
        a, _ = self.invoke("verify-build", "--manifest", "manifest.json", code=1)
        self.assertEqual({f["code"] for f in a["findings"]}, {"SIZE_MISMATCH", "HASH_MISMATCH"})
        (self.root / "build.txt").unlink()
        self.assertEqual(self.invoke("verify-build", "--manifest", "manifest.json", code=1)[0]["findings"][0]["code"], "MISSING_ARTIFACT")

    def test_manifest_traversal_and_duplicates(self):
        rows = self.manifest()
        (Path(self.temp.name) / "private.txt").write_text("private", encoding="utf-8")
        rows += [{**rows[0], "path": x} for x in (
            "../private.txt", "/absolute", "C:/absolute", "//server/share", "folder\\child",
            "file:stream", "CON.txt", "COM\u00b9.txt", "CONIN$", "file.", "BUILD.txt", "manifest.json",
        )]
        self.manifest(rows)
        result, raw = self.invoke("verify-build", "--manifest", "manifest.json", code=1)
        self.assertEqual(result["counts"]["verified"], 1)
        self.assertEqual(len(result["findings"]), 12)
        self.assertNotIn(b"private.txt", raw)
        self.assertIn("DUP_ARTIFACT", {f["code"] for f in result["findings"]})

    def test_links_and_specials(self):
        rows = self.manifest()
        hard = self.root / "hard.txt"
        try:
            os.link(self.root / "build.txt", hard)
        except OSError as exc:
            self.skipTest(f"Hardlinks unavailable: {type(exc).__name__}")
        self.manifest([{**rows[0], "path": "hard.txt"}])
        self.assertEqual(self.invoke("verify-build", "--manifest", "manifest.json", code=1)[0]["findings"][0]["code"], "UNSAFE_ARTIFACT")

    def test_symlink_and_parent_escape(self):
        rows = self.manifest()
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (outside / "file.txt").write_bytes(b"synthetic")
        try:
            (self.root / "escape").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(f"Symlinks unavailable: {type(exc).__name__}")
        self.manifest([{**rows[0], "path": "escape/file.txt"}])
        self.assertEqual(self.invoke("verify-build", "--manifest", "manifest.json", code=1)[0]["findings"][0]["code"], "UNSAFE_ARTIFACT")

    @unittest.skipUnless(os.name == "nt", "Windows junction qualification")
    def test_windows_junction_not_followed(self):
        rows = self.manifest()
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (outside / "file.txt").write_bytes(b"synthetic")
        junction = self.root / "junction"
        import _winapi
        try:
            _winapi.CreateJunction(str(outside), str(junction))
        except OSError as exc:
            self.skipTest(f"Junction creation unavailable: {type(exc).__name__}")
        try:
            self.manifest([{**rows[0], "path": "junction/file.txt"}])
            found, _ = self.invoke("verify-build", "--manifest", "manifest.json", code=1)
            self.assertEqual(found["findings"][0]["code"], "UNSAFE_ARTIFACT")
            self.project()
            found, _ = self.invoke("check-scenes", code=1)
            self.assertIn("UNSAFE_PATH", {x["code"] for x in found["findings"]})
        finally:
            # Only remove the link, never the target directory.
            junction.rmdir()

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO not available on Windows")
    def test_fifo_not_opened(self):
        rows = self.manifest()
        os.mkfifo(self.root / "pipe")
        self.manifest([{**rows[0], "path": "pipe"}])
        self.assertEqual(self.invoke("verify-build", "--manifest", "manifest.json", code=1)[0]["findings"][0]["code"], "UNSAFE_ARTIFACT")

    def test_misuse_and_io_json_only(self):
        for args in ((), ("unknown",), ("verify-build", "--bad", "C:/private"), ("sim-combat",)):
            _, raw = self.invoke(*args, code=2, root=False)
            self.assertNotIn(b"private", raw)
        self.invoke("verify-build", "--manifest", "missing.json", code=2)
        self.invoke("verify-build", "--manifest", "../secret.json", code=2)
        self.write("manifest.json", '{"schema":1,"schema":1,"artifacts":[]}')
        self.assertEqual(self.invoke("verify-build", "--manifest", "manifest.json", code=2)[0]["findings"][0]["code"], "INVALID_JSON")
        self.write("manifest.json", '{"schema":1,"artifacts":[{"path":"test","size":true,"sha256":"abc"}]}')
        self.invoke("verify-build", "--manifest", "manifest.json", code=2)
        self.invoke("--help", root=False)

    def test_repo_examples(self):
        for command, path, arg in (
            ("check-scenes", FIXTURES / "project", []),
            ("sim-combat", FIXTURES, ["--fixture", "combat.json"]),
            ("verify-build", FIXTURES, ["--manifest", "manifest.json"]),
        ):
            result = subprocess.run([sys.executable, "-B", str(CLI), command, "--root", str(path), *arg, "--json"],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stderr, b"")


if __name__ == "__main__":
    unittest.main(verbosity=2)
