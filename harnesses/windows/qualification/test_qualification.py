from pathlib import Path
import hashlib
import json
import os
import subprocess
import tempfile
import unittest

import qualification as q


class ExactQualification(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="qualification-example-")
        self.root = Path(self.tmp.name)
        self.artifact = self.put("fixture.bin", b"not executable - synthetic")
        self.definition = "1"*64
        self.plan = {
            "schema": 1,
            "candidate": {"project":"example", "commit":"2"*40, "tree":"3"*40},
            "artifacts":[self.artifact],
            "environment":{"id":"offline-guest-example","descriptor_sha256":"4"*64,
                           "tool_pins_sha256":"5"*64},
            "checks":[{"id":"message", "dimension":"hotkey-native-message",
                       "definition_sha256":self.definition, "kind":"synthetic",
                       "artifact":"fixture.bin"},
                      {"id":"physical", "dimension":"hotkey-physical",
                       "definition_sha256":self.definition, "kind":"manual",
                       "artifact":"fixture.bin"}],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, data):
        (self.root / name).write_bytes(data)
        return {"name":name,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()}

    def seal(self):
        return self.put("plan.json", json.dumps(self.plan).encode())["sha256"]

    def verify(self):
        return q.verify_plan(self.root, "plan.json", self.seal())

    def test_exact_plan(self):
        self.assertEqual(self.verify(), self.plan)

    def test_wrong_artifact(self):
        (self.root/"fixture.bin").write_bytes(b"x"*self.artifact["size"])
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            self.verify()

    def test_wrong_reviewed_plan(self):
        self.seal()
        with self.assertRaisesRegex(ValueError,"reviewed hash"):
            q.verify_plan(self.root,"plan.json","a"*64)

    def test_unsafe_paths(self):
        for name in ("../fixture.bin","C:fixture.bin","NUL.txt","folder/file.bin",
                     "fixture.bin:stream","fixture.bin."):
            with self.subTest(name=name):
                self.plan["artifacts"][0]["name"] = name
                with self.assertRaises(ValueError):
                    self.verify()

    def test_duplicate_ids(self):
        self.plan["checks"][1]["id"]="MESSAGE"
        with self.assertRaisesRegex(ValueError,"Duplicate check"):
            self.verify()

    def test_physical_cannot_synthetic(self):
        self.plan["checks"][1]["kind"]="synthetic"
        with self.assertRaisesRegex(ValueError,"Physical hotkey"):
            self.verify()

    def test_uac_cannot_automated(self):
        self.plan["checks"][1]["dimension"]="uac"
        self.plan["checks"][1]["kind"]="automated"
        with self.assertRaisesRegex(ValueError,"UAC"):
            self.verify()

    def test_unrecognized_dimension(self):
        self.plan["checks"][0]["dimension"]="arbitrary-run"
        with self.assertRaisesRegex(ValueError,"Unknown dimension"):
            self.verify()

    def test_duplicate_json(self):
        h=self.put("plan.json",b'{"schema":1,"schema":1}')["sha256"]
        with self.assertRaisesRegex(ValueError,"Duplicate JSON key"):
            q.verify_plan(self.root,"plan.json",h)

    def test_file_link(self):
        target=self.root/"fixture.bin"
        other=self.root/"linked.bin"
        try:
            other.symlink_to(target)
        except OSError:
            self.skipTest("Creating symlinks not permitted in this session")
        self.plan["artifacts"][0]["name"]="linked.bin"
        self.plan["checks"][0]["artifact"]="linked.bin"
        self.plan["checks"][1]["artifact"]="linked.bin"
        with self.assertRaisesRegex(ValueError,"Linked/reparse"):
            self.verify()

    @unittest.skipUnless(os.name == "nt", "Windows junction guard")
    def test_junction_ancestry(self):
        target=self.root/"original"
        target.mkdir()
        (target/"sentinel.txt").write_bytes(b"retained")
        link=self.root/"junction"
        cmd=("$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
             "-Path $env:WQLAB_TEST_LINK -Target $env:WQLAB_TEST_TARGET | Out-Null")
        env=dict(os.environ,WQLAB_TEST_LINK=str(link),WQLAB_TEST_TARGET=str(target))
        result=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",cmd],
                              env=env,capture_output=True,timeout=15)
        if result.returncode:
            self.skipTest("Junction creation unavailable in this session")
        try:
            with self.assertRaisesRegex(ValueError,"Linked/reparse"):
                q.ordinary(link/"sentinel.txt",False)
        finally:
            # Nonrecursive removal of precisely the created junction.
            os.rmdir(link)
        self.assertEqual((target/"sentinel.txt").read_bytes(),b"retained")

    def observations(self, row):
        h=self.seal()
        self.put("observations.json",json.dumps({"schema":1,"plan_sha256":h,
                                               "observations":[row]}).encode())
        return q.verify_observations(self.root,self.verify(),"observations.json",h)

    def test_receipt_bound_and_omitted_not_run(self):
        receipt=self.put("raw.json",b'{"observed":"fixture"}')
        result=self.observations({"id":"message","kind":"synthetic",
                                  "observation":"pass","raw_receipt":receipt})
        self.assertEqual(result["observations"][0]["raw_receipt"],receipt)
        self.assertEqual(result["observations"][1]["observation"],"not-run")
        self.assertIn("no release verdict",result["interpretation"])

    def test_substituted_kind(self):
        receipt=self.put("raw.json",b'{"observed":"fixture"}')
        with self.assertRaisesRegex(ValueError,"cannot be substituted"):
            self.observations({"id":"message","kind":"native","observation":"pass","raw_receipt":receipt})

    def test_tampered_receipt(self):
        receipt=self.put("raw.json",b'{"observed":"fixture"}')
        (self.root/"raw.json").write_bytes(b"x"*receipt["size"])
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":receipt})

    def test_artifact_not_receipt(self):
        with self.assertRaisesRegex(ValueError,"cannot be reused"):
            self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":self.artifact})

    def fixed_smoke(self):
        return {"schema": 1, "fixture_sha256": "e"*64, "run_id":"f"*32,
                "platform":"windows-11-x64","tool":"fixed-native-smoke",
                "classification":"synthetic","observations":[
                    {"id":"owned-native-message","kind":"synthetic",
                     "observation":"pass","detail":"owned HWND only"}],
                "unverified":["physical-hotkey","product-tray"]}

    def test_own_synthetic_cannot_be_native(self):
        self.plan["checks"][0]["kind"] = "native"
        receipt=self.put("renamed.json",json.dumps(self.fixed_smoke()).encode())
        with self.assertRaisesRegex(ValueError,"synthetic only"):
            self.observations({"id":"message","kind":"native","observation":"pass","raw_receipt":receipt})

    def test_fixed_valid_bom_remains_synthetic(self):
        receipt=self.put("raw.log",b"\xef\xbb\xbf"+json.dumps(self.fixed_smoke()).encode())
        result=self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":receipt})
        self.assertEqual(result["observations"][0]["kind"],"synthetic")
        self.plan["checks"][0]["kind"]="native"
        with self.assertRaisesRegex(ValueError,"synthetic only"):
            self.observations({"id":"message","kind":"native","observation":"pass","raw_receipt":receipt})

    def test_malformed_json_is_not_opaque(self):
        for filename, data in (
            ("named.json",b"not json"),
            ("renamed.log",b'{"tool":"fixed-native-smoke"'),
            ("bom.log",b'\xef\xbb\xbf {"tool":"fixed-native-smoke","tool":"unrelated"}'),
            ("duplicate.json",b'{"nested":{"one":1,"one":2}}'),
            ("utf16.log",'{"tool":"fixed-native-smoke"}'.encode("utf-16")),
        ):
            with self.subTest(filename=filename):
                receipt=self.put(filename,data)
                with self.assertRaisesRegex(ValueError,"Malformed or unsupported JSON"):
                    self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":receipt})

    def test_recognized_fixed_smoke_invalid_schema_refused(self):
        for changes in ({"classification":"native"}, {"schema":True},
                        {"run_id":"invalid"}, {"observations":[]},
                        {"tool":"concealed"}):
            with self.subTest(changes=changes):
                known = self.fixed_smoke()
                known.update(changes)
                receipt=self.put("raw.log",json.dumps(known).encode())
                with self.assertRaises(ValueError):
                    self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":receipt})

    def test_failed_fixed_smoke_cannot_claim_pass(self):
        known=self.fixed_smoke()
        known["observations"][0]["observation"]="fail"
        receipt=self.put("raw.json",json.dumps(known).encode())
        with self.assertRaisesRegex(ValueError,"cannot support combined pass"):
            self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":receipt})

    def test_normalized_intake_cannot_be_raw(self):
        receipt=self.put("raw.log",b'{"interpretation":"byte-verified declared observations; independent review required; no release verdict"}')
        with self.assertRaisesRegex(ValueError,"not raw evidence"):
            self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":receipt})

    def test_legitimate_opaque_text_receipt(self):
        receipt=self.put("example.log",b"Reviewed fixture result; no structured claim.")
        result=self.observations({"id":"message","kind":"synthetic","observation":"pass","raw_receipt":receipt})
        self.assertIn("independent review required",result["interpretation"])

    def test_identical_raw_bytes_cannot_cover_distinct_checks(self):
        # Test both unlike evidence kinds and same-kind claims; the
        # independent proof must be distinct, not merely the filename.
        for other_kind, other_dimension in (("manual", "hotkey-physical"),
                                           ("synthetic", "hotkey-native-message")):
            with self.subTest(other_kind=other_kind):
                self.plan["checks"][1]["kind"] = other_kind
                self.plan["checks"][1]["dimension"] = other_dimension
                first = self.put("first.json", b'{"opaque":"same proof"}')
                second = self.put("second.json", b'{"opaque":"same proof"}')
                h = self.seal()
                self.put("observations.json", json.dumps({
                    "schema": 1, "plan_sha256": h,
                    "observations": [
                        {"id":"message","kind":"synthetic","observation":"pass","raw_receipt":first},
                        {"id":"physical","kind":other_kind,"observation":"pass","raw_receipt":second}
                    ],
                }).encode())
                with self.assertRaisesRegex(ValueError, "digest cannot be reused"):
                    q.verify_observations(self.root,self.verify(),"observations.json",h)

    def test_skip_requires_no_receipt(self):
        with self.assertRaisesRegex(ValueError,"no raw receipt"):
            self.observations({"id":"message","kind":"synthetic","observation":"skipped","raw_receipt":self.artifact})


if __name__ == "__main__":
    unittest.main()
