#!/usr/bin/env python3
"""Original synthetic regression tests for legacy and opt-in WoW audit."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
VALIDATOR = HERE / "toc_validator.py"
FIXTURE = HERE.parents[1] / "fixtures" / "wow" / "audit"


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addon = self.root / "addon"
        self.profile = self.root / "profile"
        shutil.copytree(FIXTURE / "addon", self.addon)
        shutil.copytree(FIXTURE / "profile", self.profile)
        self.toc = self.addon / "AuditDemo.toc"

    def invoke(self, *args):
        return subprocess.run([sys.executable, "-I", "-B", str(VALIDATOR), *args],
                              capture_output=True, text=True, timeout=15, check=False)

    def audit(self, expected=0, *extra):
        result = self.invoke("--audit", "--root", str(self.addon), "--toc", self.toc.name,
                             "--profile-root", str(self.profile), "--profile", "profile.json",
                             "--schema", "schema.json", "--inventory", "--json", *extra)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(result.stdout.splitlines()), 1)
        parsed = json.loads(result.stdout)
        self.assertEqual(parsed["status"], ("pass", "fail", "error")[expected])
        self.assertEqual(parsed["ok"], expected == 0)
        self.assertNotIn(str(self.root), result.stdout)
        self.assertEqual(parsed["checks"]["in_game"], "NotPerformed")
        self.assertEqual(parsed["checks"]["lua_compile"], "NotPerformed")
        return parsed

    def codes(self, expected):
        return [item["code"] for item in self.audit(expected)["findings"]]

    def edit_json(self, name, edit):
        target = self.profile / name
        value = json.loads(target.read_text(encoding="utf-8"))
        edit(value)
        target.write_text(json.dumps(value), encoding="utf-8")

    def test_positive_order_and_determinism(self):
        first = self.audit()
        self.assertEqual(first, self.audit())
        self.assertEqual([x["path"] for x in first["loadOrder"]],
                         ["UI/Root.xml", "Shared/More.xml", "Locales/enUS.lua", "Core.lua"])
        self.assertEqual(first["checks"]["toc_interface"], "MatchedDeclaration")
        self.assertEqual(first["checks"]["savedvariables_contract"], "CheckedDeclaredContract")
        self.assertEqual(first["profile"]["identityEvidenceKind"], "synthetic")
        self.assertEqual([x["path"] for x in first["findings"]], ["Locales/frFR.lua", "Unused.tga"])
        self.assertEqual(first["counts"]["findings"], 0)
        self.assertEqual(first["counts"]["warnings"], 2)

    def test_legacy_report(self):
        result = self.invoke(str(self.toc), "--json")
        data = json.loads(result.stdout)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(set(data), {"ok", "results"})
        self.assertEqual(set(data["results"][0]), {"toc", "ok", "errors", "warnings", "meta", "files"})
        self.assertEqual(data["results"][0]["files"], ["UI/Root.xml"])

    def test_legacy_unsafe_and_strict_deprecated(self):
        self.toc.write_text("## Interface: 99999\n## Title: Test\n../secret.lua\n", encoding="utf-8")
        (self.root / "secret.lua").write_text("GetSpellInfo()", encoding="utf-8")
        result = self.invoke(str(self.toc), "--json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("unsafe", result.stdout)
        self.assertNotIn("GetSpellInfo", result.stdout)
        self.toc.write_text("## Interface: 99999\n## Title: Test\nCore.lua\n", encoding="utf-8")
        (self.addon / "Core.lua").write_text("GetSpellInfo()", encoding="utf-8")
        self.assertEqual(self.invoke(str(self.toc), "--strict-deprecated").returncode, 1)

    def test_actual_interface_mismatch(self):
        self.toc.write_text("## Interface: 12345\n## Title: Test\nCore.lua\n", encoding="utf-8")
        self.assertIn("INTERFACE_MISMATCH", self.codes(1))

    def test_profile_hash_mismatch(self):
        (self.profile / "identity.json").write_text("{}", encoding="utf-8")
        self.assertIn("EVIDENCE_HASH", self.codes(1))

    def test_profile_evidence_value_mismatch(self):
        p = self.profile / "identity.json"
        value = json.loads(p.read_text())
        value["build"] = "mismatch"
        p.write_text(json.dumps(value))
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        self.edit_json("profile.json", lambda v: v["identityEvidence"].update(sha256=sha))
        self.assertIn("EVIDENCE_MISMATCH", self.codes(1))

    def test_profile_requires_exact_family_and_separate_receipts(self):
        self.edit_json("profile.json", lambda v: v.pop("family"))
        self.assertIn("SCHEMA", self.codes(2))

    def test_duplicate_json_keys(self):
        (self.profile / "profile.json").write_text('{"schemaVersion":1,"schemaVersion":1}', encoding="utf-8")
        self.assertIn("INVALID_JSON", self.codes(2))

    def test_contract_scope_and_version(self):
        def edit(v):
            v["variables"]["DemoDB"]["scope"] = "character"
            v["variables"]["DemoDB"]["defaults"]["schemaVersion"] = False
        self.edit_json("schema.json", edit)
        codes = self.codes(1)
        self.assertIn("SAVEDVARIABLE_SCOPE", codes)
        self.assertIn("SAVEDVARIABLE_VERSION", codes)
        self.assertIn("SAVEDVARIABLE_DEFAULT_TYPE", codes)

    def test_nonfinite_defaults(self):
        p = self.profile / "schema.json"
        p.write_text(p.read_text().replace('"enabled": true', '"enabled": 1e999'))
        self.assertIn("SCHEMA", self.codes(2))

    def test_unsafe_reference_variants(self):
        for value in ("../../secret.lua", "/secret.lua", "C:secret.lua",
                      "\\\\server\\secret.lua", "x.lua:stream", "CON.lua", "fold. /x.lua"):
            with self.subTest(value=value):
                (self.addon / "UI" / "Root.xml").write_text(f'<Ui><Script file="{value}"/></Ui>')
                result = self.audit(1)
                self.assertTrue(any(x["code"] == "UNSAFE_REFERENCE" for x in result["findings"]))

    def test_missing_nested_reference(self):
        (self.addon / "Shared" / "More.xml").write_text('<Ui><Script file="Missing.lua"/></Ui>')
        self.assertIn("MISSING_FILE", self.codes(1))

    def test_cycle(self):
        (self.addon / "Shared" / "More.xml").write_text('<Ui><Include file="../UI/Root.xml"/></Ui>')
        self.assertIn("REFERENCE_CYCLE", self.codes(1))

    def test_dtd_and_external_entity(self):
        xml = self.addon / "UI" / "Root.xml"
        xml.write_text('<!DOCTYPE Ui [<!ENTITY bad SYSTEM "file:///private">]><Ui>&bad;</Ui>')
        self.assertIn("XML_UNSAFE", self.codes(2))

    def test_malformed_xml(self):
        (self.addon / "UI" / "Root.xml").write_text("<Ui><Script>")
        self.assertIn("INVALID_XML", self.codes(2))

    def test_read_size_limit(self):
        (self.addon / "Core.lua").write_bytes(b"x" * (2 * 1024 * 1024 + 1))
        self.assertIn("INPUT_LIMIT", self.codes(2))

    def test_nested_parent_outside_root(self):
        (self.addon / "Shared" / "More.xml").write_text('<Ui><Script file="../../profile/identity.json"/></Ui>')
        self.assertIn("UNSAFE_REFERENCE", self.codes(1))

    def test_hardlink_not_followed(self):
        outside = self.root / "outside.lua"
        outside.write_text("error('never executed')")
        (self.addon / "Core.lua").unlink()
        os.link(outside, self.addon / "Core.lua")
        self.assertIn("UNSAFE_REFERENCE", self.codes(1))

    def test_symlink_not_followed_when_supported(self):
        outside = self.root / "outside.lua"
        outside.write_text("error('never executed')")
        (self.addon / "Core.lua").unlink()
        try:
            (self.addon / "Core.lua").symlink_to(outside)
        except OSError:
            self.skipTest("Local filesystem does not permit link creation.")
        self.assertIn("UNSAFE_REFERENCE", self.codes(1))

    @unittest.skipUnless(os.name == "nt", "NTFS-specific directory junction case.")
    def test_windows_junction_not_followed(self):
        outside = self.root / "external-directory"
        outside.mkdir()
        (outside / "Target.lua").write_text("error('never executed')")
        link = self.addon / "Junction"
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                                capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            self.skipTest("Local filesystem does not permit junction creation.")
        self.addCleanup(os.rmdir, link)
        (self.addon / "UI" / "Root.xml").write_text('<Ui><Script file="../Junction/Target.lua"/></Ui>')
        self.assertIn("UNSAFE_REFERENCE", self.codes(1))
        self.assertTrue((outside / "Target.lua").exists())

    def test_depth_budget(self):
        for i in range(34):
            (self.addon / f"Depth{i}.xml").write_text(f'<Ui><Include file="Depth{i+1}.xml"/></Ui>')
        self.toc.write_text("## Interface: 99999\n## Title: Test\nDepth0.xml\n")
        self.assertIn("INPUT_LIMIT", self.codes(2))

    def test_global_write_and_api_hints_are_advisory(self):
        (self.addon / "Core.lua").write_text("_G.TestGlobal = true\nGetSpellInfo()\n")
        codes = self.codes(0)
        self.assertIn("EXPLICIT_GLOBAL_WRITE_HINT", codes)
        self.assertIn("API_SPELLING_HINT", codes)

    def test_no_target_code_execution(self):
        sentinel = self.addon / "never-created.txt"
        target = json.dumps(sentinel.as_posix())
        (self.addon / "Core.lua").write_text(f'local f = io.open({target}, "w")\nf:write("bad")\nf:close()')
        self.audit()
        self.assertFalse(sentinel.exists())

    def test_json_usage_and_help(self):
        result = self.invoke("--audit", "--json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout)["status"], "error")
        result = self.invoke("--audit", "--help", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertIn("help", json.loads(result.stdout))


if __name__ == "__main__":
    unittest.main()
