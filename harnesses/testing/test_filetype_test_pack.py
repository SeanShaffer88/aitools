"""FileTypeTestPack synthetic contract. No sample execution or external oracle process."""
import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/testing/filetype-test-pack.py"
spec = importlib.util.spec_from_file_location("ftt", SCRIPT)
ftt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ftt)


class Tests(unittest.TestCase):
    def setUp(self):
        # CI uses the runner's scratch root. Local Windows must explicitly choose
        # a dedicated directory outside its user profile and checkout.
        explicit = os.environ.get("FILETYPE_TEST_SCRATCH")
        if explicit:
            parent = ftt.local_scratch(explicit)
        else:
            candidates = [x for x in (os.environ.get("RUNNER_TEMP"), tempfile.gettempdir()) if x]
            for candidate in candidates:
                try:
                    parent = ftt.local_scratch(candidate)
                    break
                except (ftt.Refused, ftt.ARCHIVE.Finding, ftt.ARCHIVE.InputError, OSError):
                    continue
            else:
                self.fail("Select a dedicated scratch root with FILETYPE_TEST_SCRATCH")
        self.temp = tempfile.TemporaryDirectory(prefix="ftt-test-", dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.scratch = str(Path(self.temp.name))

    def plan(self, name="pack", ids=None):
        return ftt.plan_for(self.scratch, name, ids or ftt.selected("all", None))

    def generate(self, name="pack", ids=None):
        ids = ids or ftt.selected("all", None)
        _, _, manifest, _, digest = self.plan(name, ids)
        result = ftt.make_pack(self.scratch, name, ids, digest)
        return Path(self.scratch)/name, manifest, result["manifest_sha256"]

    def cli(self, *args):
        p = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *args], capture_output=True, text=True, timeout=20)
        return p.returncode, json.loads(p.stdout)

    def test_catalog_and_schema(self):
        ids = ftt.selected("all", None)
        manifest = ftt.manifest_for(ids)
        self.assertEqual(len(ids), 32)
        self.assertEqual(len(ftt.selected("structured", None)), 14)
        self.assertEqual(len(ftt.selected("core", None)), 12)
        self.assertEqual(len(ftt.selected("negative", None)), 6)
        self.assertEqual(set(r["family"] for r in manifest["fixtures"]), {"png","pdf","text","csv","json","zip","wav","tsv","xml","html","ini","sqlite"})
        schema = json.loads(SCRIPT.with_name("filetype-test-pack-manifest.schema.json").read_text(encoding="utf-8-sig"))
        fields = set(schema["$defs"]["fixture"]["required"])
        self.assertEqual(set(manifest), set(schema["required"]))
        self.assertLessEqual(len(manifest["fixtures"]), schema["properties"]["fixtures"]["maxItems"])
        self.assertEqual(manifest["schema"], schema["properties"]["schema"]["const"])
        self.assertEqual(manifest["version"], schema["properties"]["version"]["const"])
        self.assertLessEqual(manifest["total_bytes"], schema["properties"]["total_bytes"]["maximum"])
        for record in manifest["fixtures"]:
            self.assertEqual(set(record), fields)
            self.assertEqual(record["execution"], "never")
            self.assertTrue(ftt.HEX.fullmatch(record["sha256"]))
            # Check the schema's finite recipe constraints without a new dependency.
            for key, constraint in schema["$defs"]["fixture"]["properties"].items():
                value = record[key]
                if "enum" in constraint:
                    self.assertIn(value, constraint["enum"], key)
                if "const" in constraint:
                    self.assertEqual(value, constraint["const"], key)
                if "pattern" in constraint:
                    self.assertTrue(re.fullmatch(constraint["pattern"], value), key)
                if "minimum" in constraint:
                    self.assertGreaterEqual(value, constraint["minimum"], key)
                if "maximum" in constraint:
                    self.assertLessEqual(value, constraint["maximum"], key)
        for _, digest, _ in ftt.TOOL_PINS.values():
            self.assertTrue(ftt.HEX.fullmatch(digest))

    def test_original_manifest_identity_unchanged(self):
        core = ftt.selected("core", None)
        negative = ftt.selected("negative", None)
        for ids, expected in (
            (core, "c597f66024a2f20b547b54c9b7f953fea2ba7e219ffb3f8f5e822372f88cc8a8"),
            (negative, "394ac0ee60a553bc610cd1a08769557ec7e845a9be98493a245ffad838362d66"),
            (sorted(core + negative), "bed359d2dc55efdef488cc600832e41b8ff9e627fd23a38c2404c41b7c94e9bd"),
        ):
            self.assertEqual(ftt.sha(ftt.canonical(ftt.manifest_for(ids))), expected)

    def test_fixed_cross_platform_manifest_bytes(self):
        original = sorted(ftt.selected("core", None) + ftt.selected("negative", None))
        for profile, ids, expected in (
            ("original-18", original, "bed359d2dc55efdef488cc600832e41b8ff9e627fd23a38c2404c41b7c94e9bd"),
            ("structured", ftt.selected("structured", None), "e0361d0de2ae6fcfde9e27be82a7cc7ea0db8a01f818fa89207cf841a8d4259d"),
            ("all", ftt.selected("all", None), "571e9ff1add877569afbe6b85b635349cf5bc3063ad9a3400b0377b50a3bd46a"),
        ):
            with self.subTest(profile=profile):
                path, manifest, result_digest = self.generate(profile, ids)
                actual = ftt.sha((path/"manifest.json").read_bytes())
                self.assertEqual(actual, expected)
                self.assertEqual(result_digest, expected)
                for record in manifest["fixtures"]:
                    self.assertEqual(ftt.sha((path/record["path"]).read_bytes()), record["sha256"])
                print(f"FileTypeTestPack {profile}: {len(manifest['fixtures'])} fixtures; manifest SHA-256 {actual}", flush=True)

    def test_structured_cli_actual_and_negative_semantics(self):
        code, plan = self.cli("plan", "--scratch-root", self.scratch, "--name", "structured-pack", "--profile", "structured")
        self.assertEqual(code, 0)
        code, made = self.cli("generate", "--scratch-root", self.scratch, "--name", "structured-pack", "--profile", "structured", "--approve-plan", plan["plan_sha256"])
        self.assertEqual((code, made["files"]), (0, 14))
        code, report = self.cli("verify", "--scratch-root", self.scratch, "--name", "structured-pack", "--manifest-sha256", made["manifest_sha256"], "--oracle", "independent")
        self.assertIn(code, (0, 3))
        by_id = {row["id"]: row for row in report["results"]}
        self.assertEqual(set(by_id), set(ftt.selected("structured", None)))
        negatives = {"tsv-broken-quote", "xml-unclosed", "ini-duplicate", "sqlite-truncated"}
        for id_, row in by_id.items():
            self.assertEqual(row["expected_signature"], row["observed_signature"])
            if row["status"] == "not-run":
                self.assertTrue(id_.startswith("sqlite-"))
                self.assertNotEqual(row["verified_validity"], "valid-verified")
            else:
                self.assertEqual(row["status"], "pass", id_)
                self.assertEqual(row["verified_validity"], "intentional-invalid" if id_ in negatives else "valid-verified")
        self.assertEqual(by_id["ini-bom-empty"]["oracles"][0]["observed"]["sections"][0][1][:2], [["Case", "ALPHA"], ["case", "BETA"]])

    def test_sqlite_frozen_provenance_and_reader_refusal(self):
        mod = ftt.STRUCTURED
        b = mod.sqlite_bytes()
        self.assertEqual(len(b), 1024)
        self.assertEqual(ftt.sha(b), mod.SQLITE_SHA256)
        if mod.sqlite3 is not None and mod.sqlite3.sqlite_version == mod.SQLITE_GENERATOR_VERSION:
            conn = mod.sqlite3.connect(":memory:")
            try:
                if hasattr(conn, "serialize"):
                    self.assertEqual(mod.regenerate_sqlite_for_provenance(), b)
            finally:
                conn.close()
        negative = ftt.manifest_for(["sqlite-truncated"])["fixtures"][0]
        with patch.object(mod, "sqlite_observation", return_value=("oracle-error", {})):
            result = ftt.internal_observation(negative, b[:512])
            self.assertEqual(result["status"], "fail")
        with patch.object(mod, "sqlite_observation", return_value=None):
            self.assertEqual(ftt.internal_observation(negative, b[:512])["status"], "not-run")

    def test_two_fresh_runs_same_bytes(self):
        a, m, digest = self.generate("pack-a")
        b, n, digest_b = self.generate("pack-b")
        self.assertEqual((m,digest),(n,digest_b))
        for row in m["fixtures"]:
            self.assertEqual((a/row["path"]).read_bytes(), (b/row["path"]).read_bytes())
            self.assertEqual(ftt.sha((a/row["path"]).read_bytes()),row["sha256"])
        self.assertEqual((a/"manifest.json").read_bytes(),(b/"manifest.json").read_bytes())

    def test_plan_no_write_and_bound_to_destination(self):
        _, _, _, _, digest = self.plan("pack-a")
        self.assertFalse((Path(self.scratch)/"pack-a").exists())
        with self.assertRaises(ftt.Refused):
            ftt.make_pack(self.scratch,"pack-b",ftt.selected("all",None),digest)
        self.assertFalse((Path(self.scratch)/"pack-b").exists())
        with self.assertRaises(ftt.Refused):
            ftt.make_pack(self.scratch,"pack-a",["text-ascii"],digest)
        self.assertFalse((Path(self.scratch)/"pack-a").exists())

    def test_no_overwrite_existing_and_case_alias(self):
        _, _, _, _, digest = self.plan("pack")
        p = Path(self.scratch)/"PACK"
        p.mkdir(); sentinel=p/"keep.txt";sentinel.write_bytes(b"keep")
        with self.assertRaises(ftt.Refused):
            ftt.make_pack(self.scratch,"pack",ftt.selected("all",None),digest)
        self.assertEqual(sentinel.read_bytes(),b"keep")
        self.assertEqual(set(x.name for x in Path(self.scratch).iterdir()),{"PACK"})

    def test_refuse_path_and_selection(self):
        for name in ("../outside","a/b","a\\b","NUL","CON","COM1","x.","x ","x:stream",".","a~1"):
            with self.assertRaises(ftt.Refused):self.plan(name)
        for bad in ("png-red,png-red","missing", "png-bad-crc"):
            with self.assertRaises(ftt.Refused):ftt.selected("core",bad)
        with self.assertRaises(ftt.Refused):ftt.local_scratch(str(ROOT))
        with self.assertRaises(ftt.Refused):ftt.local_scratch(str(Path.home()))
        with self.assertRaises(ftt.Refused):ftt.local_scratch(self.scratch+os.sep+"..")

    def test_hardlink_refusal(self):
        p, _, digest = self.generate(ids=["text-ascii"])
        source=p/"core/text-ascii.txt"
        alias=Path(self.scratch)/"alias.txt"
        try:os.link(source,alias)
        except OSError:self.skipTest("filesystem cannot create hardlink")
        with self.assertRaises(ftt.ARCHIVE.Finding):ftt.verify_bytes(self.scratch,"pack",digest)
        self.assertEqual(source.read_bytes(),alias.read_bytes())
        alias.unlink()

    def test_symlink_refusal(self):
        p, _, digest = self.generate(ids=["text-ascii"])
        target=Path(self.scratch)/"link"
        try:target.symlink_to(p,target_is_directory=True)
        except OSError:self.skipTest("symlink privilege unavailable")
        with self.assertRaises(ftt.ARCHIVE.Finding):ftt.verify_bytes(self.scratch,"link",digest)

    @unittest.skipUnless(os.name == "nt", "native Windows handle sharing")
    def test_native_held_file_and_directory(self):
        p, _, digest = self.generate(ids=["text-ascii"])
        source=p/"core/text-ascii.txt"
        original=source.read_bytes()
        with ftt.hold_dirs(source.parent), ftt.windows_hold(source, False):
            with self.assertRaises(OSError):
                with source.open("wb") as handle:
                    handle.write(b"must not write")
            with self.assertRaises(OSError):p.rename(Path(self.scratch)/"moved")
            self.assertEqual(source.read_bytes(), original)
        ftt.verify_bytes(self.scratch,"pack",digest)

    def test_tamper_and_extra(self):
        p, _, digest = self.generate(ids=["text-ascii"])
        source=p/"core/text-ascii.txt";source.write_bytes(b"tamper")
        with self.assertRaises(ftt.Mismatch):ftt.verify_bytes(self.scratch,"pack",digest)
        source.write_bytes(ftt.CATALOG["text-ascii"]["build"]())
        extra=p/"extra.txt";extra.write_bytes(b"keep")
        with self.assertRaises(ftt.Mismatch):ftt.verify_bytes(self.scratch,"pack",digest)
        self.assertEqual(extra.read_bytes(),b"keep")

    def test_manifest_rehashed_tamper_still_refused(self):
        p,m,_=self.generate(ids=["text-ascii"])
        m["fixtures"][0]["path"]="../outside.txt"
        data=ftt.canonical(m);(p/"manifest.json").write_bytes(data)
        with self.assertRaises(ftt.Mismatch):ftt.verify_bytes(self.scratch,"pack",ftt.sha(data))
        data=b'{"schema":1,"schema":1,"fixtures":[]}'
        (p/"manifest.json").write_bytes(data)
        with self.assertRaises(ftt.Mismatch):ftt.verify_bytes(self.scratch,"pack",ftt.sha(data))

    def test_cancellation_and_partial_not_reusable(self):
        _,_,m,_,digest=self.plan()
        ids=ftt.selected("all",None)
        with self.assertRaises(ftt.Cancelled):ftt.make_pack(self.scratch,"pack",ids,digest,lambda:True)
        self.assertFalse((Path(self.scratch)/"pack").exists())
        calls=[0]
        def cancel():
            calls[0]+=1
            return calls[0]>=5
        with self.assertRaises(ftt.Cancelled):ftt.make_pack(self.scratch,"pack",ids,digest,cancel)
        p=Path(self.scratch)/"pack"
        self.assertTrue(p.exists());self.assertFalse((p/"manifest.json").exists())
        with self.assertRaises(ftt.Refused):ftt.make_pack(self.scratch,"pack",ids,digest)

    def test_two_writers_same_name_no_overwrite(self):
        ids=["text-ascii"]
        _,_,_,_,digest=self.plan(ids=ids)
        b=threading.Barrier(2);out=[]
        def work():
            b.wait()
            try:ftt.make_pack(self.scratch,"pack",ids,digest);out.append("success")
            except (ftt.Refused,OSError):out.append("refused")
        ts=[threading.Thread(target=work) for _ in range(2)]
        for t in ts:t.start()
        for t in ts:t.join(10)
        self.assertEqual(sorted(out),["refused","success"])
        self.assertEqual((Path(self.scratch)/"pack/core/text-ascii.txt").read_bytes(),ftt.CATALOG["text-ascii"]["build"]())

    def test_internal_known_answers(self):
        for r in ftt.manifest_for(ftt.selected("all",None))["fixtures"]:
            data=ftt.CATALOG[r["id"]]["build"]()
            obs=ftt.internal_observation(r,data)
            if r["family"]=="pdf" or (r["family"] in ("png", "sqlite") and obs["status"]=="not-run"):
                self.assertEqual(obs["status"],"not-run")
            else:self.assertEqual(obs["status"],"pass",r["id"])

    def test_cli_real_and_missing_oracles(self):
        code,plan=self.cli("plan","--scratch-root",self.scratch,"--name","pack","--profile","all")
        self.assertEqual(code,0)
        code,out=self.cli("generate","--scratch-root",self.scratch,"--name","pack","--profile","all","--approve-plan",plan["plan_sha256"])
        self.assertEqual(code,0);self.assertEqual(out["files"],32)
        args=("verify","--scratch-root",self.scratch,"--name","pack","--manifest-sha256",out["manifest_sha256"])
        code,report=self.cli(*args);self.assertEqual(code,0);self.assertEqual(report["semantic_oracles"],"not-run")
        code,report=self.cli(*args,"--oracle","independent");self.assertEqual(code,3)
        self.assertTrue(any(r["status"]=="not-run" for r in report["results"]))
        self.assertFalse(any(r["status"]=="fail" for r in report["results"]))

    def test_source_changed_after_pack_check_never_reaches_parser(self):
        p,_,digest=self.generate(ids=["png-red"])
        original=ftt.verify_bytes
        def stale(*args):
            result=original(*args)
            (p/"core/png-red.png").write_bytes(b"unreviewed replacement")
            return result
        with patch.object(ftt,"verify_bytes",side_effect=stale), patch.object(ftt,"internal_observation",side_effect=AssertionError("unverified bytes reached parser")):
            with self.assertRaisesRegex(ftt.Mismatch,"FIXTURE_CHANGED_BEFORE_PARSER"):
                ftt.semantic_verify(self.scratch,"pack",digest,{})

    def test_pdf_negative_requires_actual_document_rejection(self):
        p,m,_=self.generate(ids=["pdf-incomplete"])
        record=m["fixtures"][0]
        # An unrelated process failure must not count as rejection.
        with patch.object(ftt,"bounded_process",side_effect=[(2,b""),(-1073741515,b"")]):
            receipts=ftt.external_receipt(record,p,{"qpdf":Path("qpdf.exe"),"pdftoppm":Path("pdftoppm.exe")},lambda:False)
        self.assertEqual([r["status"] for r in receipts],["pass","fail"])

    def test_unknown_oracle_never_launched(self):
        p,_,digest=self.generate(ids=["pdf-vector"])
        fake=Path(self.scratch)/"qpdf.exe";fake.write_bytes(b"not an executable")
        with patch.object(ftt,"bounded_process",side_effect=AssertionError("must not launch")):
            with self.assertRaises(ftt.Refused):ftt.semantic_verify(self.scratch,"pack",digest,{"qpdf":str(fake)})
        self.assertEqual(fake.read_bytes(),b"not an executable")


if __name__ == "__main__":
    unittest.main()
