# SPDX-License-Identifier: MIT
import copy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import synthetic_cli_contract as h

class Contract(unittest.TestCase):
    def preview(self, exact):
        return 3,{"status":"HOLD","findings":[{"code":"SYNTHETIC_PREVIEW","severity":"HOLD"}],"data":{"preview":{"cache_closed":True,"observed_status":{"current":True,"pending":False,"paused":False,"generation":1},"results":{"exact":exact}}}}
    def test_preview_positive(self):
        h.check_preview(self.preview({"path":"a","hash":"a"*64,"generation":1,"parse_state":"ok"}),"a","a"*64)
        h.check_preview(self.preview(None),"a","b"*64,True)
    def test_false_pass_cases(self):
        good=self.preview(None)
        for kind in range(8):
            code,obj=copy.deepcopy(good); p=obj["data"]["preview"]
            if kind==0: del p["results"]
            elif kind==1: del p["results"]["exact"]
            elif kind==2: p["results"]["exact"]={}
            elif kind==3: p["cache_closed"]=False
            elif kind==4: p["observed_status"]["generation"]=True
            elif kind==5: obj["status"]="PASS"
            elif kind==6: code=0
            else: obj["findings"]=[]
            with self.subTest(kind=kind),self.assertRaises(h.Hold): h.check_preview((code,obj),"a","b"*64,True)
    def test_bad_json(self):
        for data in [b'{"x":1,"x":2}',b'{} {}',b'{"x":NaN}',b'\xff',b' '*(h.MAX_OUTPUT+1)]:
            with self.subTest(data=data[:30]),self.assertRaises(h.Hold): h.json_strict(data)
    def test_context(self):
        v=(0,{"status":"PASS","findings":[],"data":{"selected":{"id":"current","sha256":"c"*64,"text":"section"},"rejected":[{"id":"stale","reason":"stale revision"}]}})
        h.check_context(v,"c"*64,"section")
        v[1]["data"]["rejected"][0]["reason"]="other"
        with self.assertRaises(h.Hold): h.check_context(v,"c"*64,"section")
    def test_resource_simulator(self):
        self.assertEqual(h.simulated_policy({"ready":True,"fresh":True}),"PROPOSE_ONLY")
        for obs in [None,{},True,{"ready":1,"fresh":True},{"ready":True,"fresh":False},{"ready":False,"fresh":True},{"ready":True,"fresh":True,"unexpected":1}]:
            self.assertEqual(h.simulated_policy(obs),"HOLD")
    def test_roster_and_pin(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); path=root/"x";path.write_bytes(b"abc")
            before=h.roster(root); (root/"added").mkdir();self.assertNotEqual(h.roster(root),before)
            h.pin_binary(path,h.digest(b"abc"))
            for pin in ["a"*64,"x","G"*64]:
                with self.assertRaises(h.Hold):h.pin_binary(path,pin)
            path.write_bytes(b"z"); self.assertNotEqual(h.roster(root),before)
    def test_links_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); target=root/"target";target.write_bytes(b"x")
            link=root/"alias"
            try: os.link(target,link)
            except OSError: self.skipTest("Hardlinks unsupported in test filesystem")
            with self.assertRaises(h.Hold):h.roster(root)
    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); target=root/"target";target.write_bytes(b"x")
            try:(root/"link").symlink_to(target)
            except OSError:self.skipTest("Symlink privilege unavailable")
            with self.assertRaises(h.Hold): h.roster(root)
    def test_mock_protocol(self):
        # Fake callback validates checks, not executable or native product behavior.
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            def fake(exe,pin,r,args):
                if args[0]=="context":
                    b=(r/"reference/skills/current/SKILL.md").read_bytes(); text=b.decode().split("## Irrelevant")[0].split("## Planned check")[1]
                    return 0,{"status":"PASS","findings":[],"data":{"selected":{"id":"current","sha256":h.digest(b),"text":"## Planned check"+text},"rejected":[{"id":"stale","reason":"stale revision"}]}}
                record="records/example.json"; rh=h.digest((r/record).read_bytes()); exact={"path":record,"hash":rh,"generation":1,"parse_state":"ok"} if args[-1]==rh else None
                return self.preview(exact)
            result=h.execute_checks(root,Path("unused"),"unused",fake)
            self.assertEqual(result["production_admission"],"NOT_TESTED")
            self.assertEqual(result["mock_cli"]["wrong_digest"],"PASS")
    def test_bounded_runner_diagnostics(self):
        class Child:
            def __init__(self,stdout,stderr=b"",running=False):self.stdout=io.BytesIO(stdout);self.stderr=io.BytesIO(stderr);self.running=running;self.returncode=0;self.killed=False
            def poll(self):return None if self.running else self.returncode
            def kill(self):self.killed=True;self.running=False
            def wait(self,timeout):return 0
        with patch.object(h,"safe_absolute"),patch.object(h,"pin_binary"):
            for child,code in [(Child(b"x"*(h.MAX_OUTPUT+1)),"OUTPUT_BUDGET"),(Child(b"{}",b"diagnostic"),"UNEXPECTED_STDERR"),(Child(b"{} {}"),"INVALID_JSON"),(Child(b"",running=True),"PROCESS_TIMEOUT")]:
                with self.subTest(code=code),patch.object(h.subprocess,"Popen",return_value=child),patch.object(h,"TIMEOUT",.05),self.assertRaisesRegex(h.Hold,code):h.run_bounded(Path("unused"),"unused",Path("unused"),["context"])
    def test_main_retains_fixture_by_default(self):
        with tempfile.TemporaryDirectory() as temp:
            parent=Path(temp).resolve(); exe=parent/"trusted.exe";exe.write_bytes(b"test")
            def fake_checks(root,exe,pin):
                (root/"evidence.txt").write_text("synthetic",encoding="utf-8")
                return {"scope":"synthetic_only","production_admission":"NOT_TESTED"}
            argv=["harness","--exe",str(exe),"--sha256",h.digest(b"test"),"--fixture-parent",str(parent)]
            with patch.object(h,"execute_checks",side_effect=fake_checks),patch("sys.argv",argv),patch("builtins.print"):
                self.assertEqual(h.main(),0)
            fixtures=list(parent.glob("cli-contract-*"));self.assertEqual(len(fixtures),1)
            self.assertEqual((fixtures[0]/"evidence.txt").read_text(encoding="utf-8"),"synthetic")
    def test_require_optimized(self):
        with self.assertRaises(h.Hold):h.require(False,"EXPECTED")

if __name__=="__main__": unittest.main()
