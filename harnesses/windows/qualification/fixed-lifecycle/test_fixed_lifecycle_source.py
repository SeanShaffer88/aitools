"""Compile-only recorder, pure data and fixed inert-child tests. Never run the installer recorder or fixture."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
RECORDER = HERE / "FixedLifecycleRecorder.cs"
SOURCE = RECORDER.read_text(encoding="utf-8")
HELPER_FILE = HERE / "FixtureRecorderNative.cs"
HELPER = HELPER_FILE.read_text(encoding="utf-8")
MSI_FILE = HERE / "MsiFixtureRegistration.cs"
MSI_CASES = HERE / "MsiRegistrationCases.cs"
DATA_FILE = HERE / "FixtureReceiptData.cs"
DATA_CASES = HERE / "FixtureReceiptDataCases.cs"
IDENTITY_FILE = HERE / "FixtureOwnedProcessIdentity.cs"
IDENTITY_CASES = HERE / "FixtureOwnedProcessIdentityCases.cs"
PINS = json.loads((ROOT / "fixtures/testing/fixed-lifecycle-recorder/pins.json").read_text(encoding="utf-8"))
STAGES = ("before", "installed", "upgraded", "uninstalled", "portable-old", "portable-relocated")


class FixedLifecycleSource(unittest.TestCase):
    def test_exact_reviewed_original_fixture_bytes(self):
        for name, digest in PINS["source_sha256"].items():
            with self.subTest(name=name):
                self.assertEqual(hashlib.sha256((HERE / "fixture-source" / name).read_bytes()).hexdigest(), digest)

    def test_artifact_pins_fixed_and_native_uncertified(self):
        self.assertFalse(PINS["native_execution_verified"])
        for case, artifacts in PINS["case_artifacts"].items():
            self.assertEqual(len(artifacts), 5)
            for name, digest in artifacts.items():
                self.assertEqual(SOURCE.count(digest), 1, case)
            self.assertEqual(sum(name.endswith(".zip") for name in artifacts), 1)
        self.assertIn(PINS["synthetic_public_key_sha256"], SOURCE)

    def test_no_general_command_or_privilege_input(self):
        self.assertIn("private static void Main()", SOURCE)
        self.assertIn('GetManifestResourceStream("FixedLifecycleApproval.json")', SOURCE)
        self.assertIn("private enum Operation { Baseline,Upgrade,Uninstall }", SOURCE)
        self.assertIn("RunOperation(Operation operation)", SOURCE)
        self.assertEqual(SOURCE.count("UseShellExecute=false"), 2)
        for forbidden in ("Invoke-Expression", "Set-ExecutionPolicy", "Process.Kill",
                          "File.Delete", "Directory.Delete", "WebClient", "HttpClient",
                          "TextBox", "OpenFileDialog", "cmd.exe", "powershell.exe",
                          "VBoxManage", "Verb=\"runas\"", "ExecutionPolicy Bypass"):
            self.assertNotIn(forbidden.lower(), SOURCE.lower())
        self.assertIn("button.Enabled=false", SOURCE)

    def test_gate_order_and_actual_receipts(self):
        admit = SOURCE.split("private void Admit()", 1)[1].split("private Dictionary<string,object> Roots", 1)[0]
        for gate in ("ordinary-token", "guest-identity", "offline", "optical-carrier",
                     "profile", "policy-identity", "plan-artifact-bytes",
                     "role-scope", "registry-scope", "fixture-root-exists"):
            self.assertIn(gate, admit)
        self.assertNotIn("Directory.CreateDirectory", admit)
        run=SOURCE.split("internal string Run()",1)[1]
        self.assertLess(run.index("Admit();"), run.index("Directory.CreateDirectory(receiptRoot)"))
        record=SOURCE.split("private void Record(",1)[1].split("private string Index()",1)[0]
        self.assertLess(record.index("WriteRaw(Path.Combine(receiptRoot,name),bytes)"),record.index("StageMatches"))
        self.assertLess(record.index("receipts.Add"),record.index('Need(match,"stage-policy-mismatch")'))
        self.assertIn('"failed"',record)
        self.assertIn('"failure.json"',SOURCE)
        self.assertIn('"process-exit-"',SOURCE)

    def test_no_manual_replacement_launch(self):
        run = SOURCE.split("Step(2);", 1)[1].split("Step(3);", 1)[0]
        self.assertIn("RunOperation(Operation.Upgrade)",run)
        self.assertIn("ExitOwned(old)",run)
        self.assertIn('WaitOwned("install"',run)
        self.assertNotIn("StartOwned",run)
        self.assertIn("TotalSeconds<65",run)
        self.assertIn("--silent-update --json",SOURCE)
        self.assertIn("/qn /norestart",SOURCE)
        for i in range(len(STAGES)):
            self.assertEqual(len(re.findall(r"Record\("+str(i)+",",SOURCE)),1)

    def test_helper_read_only_and_bounds(self):
        self.assertIn("TokenInt(id.Token, 20) == 0", HELPER)
        self.assertIn("!AnyAdministratorSid(id.Token)", HELPER)
        self.assertIn("address <= end - bytes", HELPER)
        self.assertIn("before.Links == 1", HELPER)
        self.assertIn("FileMode.Open, FileAccess.Read, FileShare.Read", HELPER)
        for forbidden in ("Process.Start", "File.Write", "CreateProcess", "SetTokenInformation"):
            self.assertNotIn(forbidden, HELPER)
        self.assertIn("snapshot-byte-budget",DATA_FILE.read_text(encoding="utf-8"))
        for guard in ("SnapshotLimit = 128L", "capture-bound-or-io",
                      "LogLimit = 8L", "FileMode.CreateNew"):
            self.assertIn(guard,SOURCE)

    def test_msi_registration_admission_and_evidence(self):
        admit = SOURCE.split("private void Admit()", 1)[1].split("private Dictionary<string,object> Roots", 1)[0]
        self.assertIn("CheckMsiRegistration(false,false)",admit)
        self.assertNotIn("Raw(",admit)
        check=SOURCE.split("private void CheckMsiRegistration",1)[1].split("internal FixedRecorder",1)[0]
        self.assertIn("uint[] contexts={2,1,4}",check)
        for name in ("State","VersionString","AssignmentType"):
            self.assertIn('"'+name+'"',check)
        self.assertLess(check.index("if(started){Mark("),check.index("Need(MsiFixtureRegistration.Matches"))
        self.assertNotIn("CurrentVersion/Uninstall",check)
        self.assertEqual(SOURCE.count("CheckMsiRegistration("),8) # declaration, admission, six stages
        pure=MSI_FILE.read_text(encoding="utf-8")
        for forbidden in ("DllImport","File.","Directory.","Process.","Registry."):
            self.assertNotIn(forbidden,pure)

    @unittest.skipUnless(os.name == "nt", "Windows Framework64 compiler for data-only tests")
    def test_pure_msi_registration_scenarios(self):
        csc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not csc.is_file():
            self.skipTest("Framework64 compiler unavailable")
        # No native adapter, recorder, approval, fixture executable or MSI linked.
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"DataOnly.exe"
            args=[str(csc),"/nologo","/target:exe","/platform:x64","/out:"+str(output),str(MSI_FILE),str(MSI_CASES)]
            result=subprocess.run(args,capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result=subprocess.run([str(output)],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(result.stdout.strip(),"MSI registration classification: 20 data-only cases passed")
            self.assertEqual(result.stderr,"")

    def test_bounded_observation_and_error_context(self):
        self.assertIn("WaitOwned(role,digest,version,p)", SOURCE)
        self.assertIn("identity=new FixtureOwnedProcessIdentity(pid,expected,sid,Mark)",SOURCE)
        self.assertNotIn("MainModule.FileName",SOURCE)
        self.assertNotIn("IntPtr held=p.Handle",SOURCE)
        self.assertIn("Need(actual==title",SOURCE)
        for key in ("substage","exception_type","hresult","win32_code","checkpoints"):
            self.assertIn('"'+key+'"',SOURCE)
        for label in ("record-serialize","record-write","record-policy","wait-owned-image","index-readback"):
            self.assertIn('"'+label+'"',SOURCE)
        identity=IDENTITY_FILE.read_text(encoding="utf-8")
        self.assertIn("OpenProcess(0x00101000,false,pid)",identity)
        self.assertIn("WaitForSingleObject(process,milliseconds)",identity)
        self.assertIn("GetExitCodeProcess(held,out code)",identity)
        self.assertIn("created==Creation&&exited>=created&&exited>0",identity)
        self.assertIn("owned.Identity.WaitForTermination(20000,Mark)",SOURCE)
        self.assertNotIn("owned.Handle.ExitCode",SOURCE)
        self.assertIn("ReadTokenUser(token)==expectedSid",identity)
        self.assertIn("Creation=NativeCreation(held)",identity)
        self.assertIn("address<=end-size",identity)
        self.assertNotIn("Process.Start",identity)

    @unittest.skipUnless(os.name == "nt", "Windows held-process native observation")
    def test_held_owned_child_exit(self):
        csc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not csc.is_file():
            self.skipTest("Framework64 compiler unavailable")
        # This test executable is its own fixed inert child; it cannot launch
        # the actual recorder, an installer, a shell or a caller-selected image.
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"OwnedChildOnly.exe"
            args=[str(csc),"/nologo","/target:exe","/platform:x64","/out:"+str(output),str(IDENTITY_FILE),str(IDENTITY_CASES)]
            result=subprocess.run(args,capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result=subprocess.run([str(output)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            rows=result.stdout.strip().splitlines()
            expected=[]
            for code in (0,17,259):
                expected.append(f"expected-exit={code}; held-exit={code}; direct-exit={code}")
                expected.append(f"held-exit-code={code}; termination-time verified; running wait refused")
            self.assertEqual(rows[:6],expected)
            self.assertIn(rows[6],("legacy-observed-wait-succeeded=true","legacy-observed-wait-succeeded=false"))
            self.assertIn(rows[7],("legacy-observed-exit-code-invalid-operation=true","legacy-observed-exit-code-invalid-operation=false"))
            print("\n".join(rows),flush=True)
            self.assertEqual(rows[8:],["Held process identity: 3 synthetic child cases passed"])
            self.assertEqual(result.stderr,"")

    @unittest.skipUnless(os.name == "nt", "Windows compile/run inert data fixtures")
    def test_nonempty_receipt_data_scenarios(self):
        csc=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not csc.is_file():
            self.skipTest("Framework64 compiler unavailable")
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"ReceiptDataOnly.exe"
            fixture=Path(directory)/"fixture"
            fixture.mkdir()
            args=[str(csc),"/nologo","/target:exe","/platform:x64","/out:"+str(output),"/reference:System.Web.Extensions.dll",
                  str(DATA_FILE),str(DATA_CASES),str(HELPER_FILE)]
            result=subprocess.run(args,capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result=subprocess.run([str(output),str(fixture)],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(result.stdout.strip(),"Receipt data: 11 synthetic checks passed")
            self.assertEqual(result.stderr,"")

    @unittest.skipUnless(os.name == "nt", "Windows Framework64 compiler only")
    def test_compile_only_with_non_executable_approval(self):
        csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if not csc.is_file():
            self.skipTest("Framework64 compiler unavailable; no native execution")
        # No actual account, plan, paths, package or approval. This invalid
        # schema cannot pass the recorder's admission guard. Never launch it.
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory); resource=d/"compile-only.json"; output=d/"CompileOnly.exe"
            resource.write_text('{"schema":0,"fixture":"compile-only; not approved"}',encoding="utf-8")
            refs=["System.dll","System.Core.dll","System.Windows.Forms.dll","System.Drawing.dll",
                  "System.Web.Extensions.dll","System.IO.Compression.dll","System.IO.Compression.FileSystem.dll"]
            args=[str(csc),"/nologo","/target:winexe","/platform:x64","/optimize+",
                  "/out:"+str(output),"/resource:"+str(resource)+",FixedLifecycleApproval.json"]
            args+=["/reference:"+ref for ref in refs]+[str(RECORDER),str(HELPER_FILE),str(MSI_FILE),str(DATA_FILE),str(IDENTITY_FILE)]
            result=subprocess.run(args,capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertTrue(output.read_bytes().startswith(b"MZ"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
