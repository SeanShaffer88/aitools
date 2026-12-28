"""FileTypeTestPack synthetic contract. No sample execution or external oracle process."""
import importlib.util
import json
import os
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
        self.assertEqual(len(ids), 18)
        self.assertEqual(len(ftt.selected("core", None)), 12)
        self.assertEqual(len(ftt.selected("negative", None)), 6)
        self.assertEqual(set(r["family"] for r in manifest["fixtures"]), {"png","pdf","text","csv","json","zip","wav"})
        schema = json.loads(SCRIPT.with_name("filetype-test-pack-manifest.schema.json").read_text(encoding="utf-8-sig"))
        fields = set(schema["$defs"]["fixture"]["required"])
        self.assertEqual(set(manifest), set(schema["required"]))
        for record in manifest["fixtures"]:
            self.assertEqual(set(record), fields)
            self.assertEqual(record["execution"], "never")
            self.assertTrue(ftt.HEX.fullmatch(record["sha256"]))
        for _, digest, _ in ftt.TOOL_PINS.values():
            self.assertTrue(ftt.HEX.fullmatch(digest))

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
            if r["family"]=="pdf" or (r["family"]=="png" and obs["status"]=="not-run"):
                self.assertEqual(obs["status"],"not-run")
            else:self.assertEqual(obs["status"],"pass",r["id"])

    def test_cli_real_and_missing_oracles(self):
        code,plan=self.cli("plan","--scratch-root",self.scratch,"--name","pack","--profile","all")
        self.assertEqual(code,0)
        code,out=self.cli("generate","--scratch-root",self.scratch,"--name","pack","--profile","all","--approve-plan",plan["plan_sha256"])
        self.assertEqual(code,0);self.assertEqual(out["files"],18)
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
