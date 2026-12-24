using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net.NetworkInformation;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

// One fixed synthetic fixture case, explicitly approved and embedded in the
// assembly at build time. No external commands, scripts, or user paths.
internal sealed class FixedRecorder
{
    private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false, true);
    private static readonly string[] Stages = {"before","installed","upgraded","uninstalled","portable-old","portable-relocated"};
    private static readonly string[] Roles = {"install","installer-state","user-state","portable-old","portable-new"};
    private static readonly string[] Operations = {"inspect","install-baseline","running-upgrade","uninstall","portable-run-close","portable-relocate-run-close"};
    private const long MaxFile = 64L * 1024 * 1024, SnapshotLimit = 128L * 1024 * 1024, LogLimit = 8L * 1024 * 1024;
    private const string Doc = "Lifecycle qualification synthetic document.", Setting = "fixture-theme=indigo", Marker = "qualification-lifecycle-portable";
    private const string SourceCommit = "7d32f158fd9eb73deb30fcb188e2eb35533e3679", SourceTree = "1825ba1421284b65541258d93e64b133a82b82ff";
    private readonly Action<string> progress;
    private readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 262144, RecursionLimit = 24 };
    private readonly Dictionary<string, string> paths = new Dictionary<string,string>(StringComparer.Ordinal);
    private readonly List<object> receipts = new List<object>();
    private Dictionary<string,object> approval, plan, policy;
    private string carrier, lab, receiptRoot, publicKey, step = "preflight", caseName, runId, planSha, policySha, sid, profileSha;
    private int build;
    private Spec spec;
    private bool started;
    private string substage="preflight";
    private readonly List<string> checkpoints=new List<string>();
    private int checkpointsDropped;
    private void Mark(string name){Need(Shape(name,@"\A[a-z0-9-]{1,80}\z"),"checkpoint-label");substage=name;if(checkpoints.Count==256){checkpoints.RemoveAt(0);checkpointsDropped++;}checkpoints.Add(name);}

    private sealed class Spec
    {
        internal readonly string Id, Lab, User, Format, Baseline, Candidate, Portable, OldPayload, NewPayload, RegistryKey, RegistryValue;
        internal readonly Dictionary<string,string> Pins;
        internal Spec(bool exe)
        {
            string prefix = exe ? "exe" : "msi";
            Id = "qualification-lifecycle-native-" + prefix; Lab = exe ? "QualificationLifecycleNative" : "QualificationLifecycleNativeMsi";
            User = exe ? "ExeUserState" : "MsiUserState"; Format = prefix;
            Baseline = "synthetic-" + prefix + "-v1" + (exe ? "-setup.exe" : ".msi");
            Candidate = "synthetic-" + prefix + "-v2" + (exe ? "-setup.exe" : ".msi");
            Portable = "synthetic-" + prefix + "-portable.zip";
            OldPayload = prefix + "-v1-payload.exe"; NewPayload = prefix + "-v2-payload.exe";
            RegistryKey = exe ? "HKCU/Software/Microsoft/Windows/CurrentVersion/Uninstall/" + Id : "HKCU/Software/QualificationLifecycleNativeMsi/Installation";
            RegistryValue = exe ? "DisplayVersion" : "Version";
            Pins = new Dictionary<string,string>(StringComparer.Ordinal);
            if (exe) {
                Pins.Add(Baseline,"04bdc5179aedb3b98c37e06f1985405fa63e208a143ae34eb3cc086bf27752de");
                Pins.Add(Candidate,"540bd850803f8b6700cf54a2ac3337dd116d7126530296b851e8902831eeb88a");
                Pins.Add(Portable,"46b342b9d8e8c21053b23236c9be94c1a07894d6c7490095139e593b38838dcc");
                Pins.Add(OldPayload,"504b1a8e41cf9618f1a574086355533a3b8dbc0205b7acc47e65aa4904f357c9");
                Pins.Add(NewPayload,"f6dc1a2d1176b6bc0e77c74a294fd455c42cf71a0c7221747f400f8b866169e6");
            } else {
                Pins.Add(Baseline,"40949cb355052523d0af356ae4a19dc75f90e246f50d72332a0e3580db842bec");
                Pins.Add(Candidate,"e93ceb7fc737f0c837fa5aea230ec6eeba8c10c2d647793cc324359b827a71fd");
                Pins.Add(Portable,"3f5b082f732def25c75a1266f888df32635b71147e51d292b5ba821837af65b2");
                Pins.Add(OldPayload,"604495073387cf94413b7a4af09bacaba9d782556e2169f4ad0b0602e471e7b4");
                Pins.Add(NewPayload,"47bc2008c916113a3bdda4077ae8aa3e9896b99eff234e1467260355f4bf0627");
            }
        }
    }
    private static Dictionary<string,object> Obj(params object[] pairs)
    {
        var result = new Dictionary<string,object>(StringComparer.Ordinal);
        for(int i=0;i<pairs.Length;i+=2) result.Add((string)pairs[i],pairs[i+1]);
        return result;
    }
    private static Dictionary<string,object> Map(object value) { var d=value as Dictionary<string,object>; Need(d!=null,"json-object"); return d; }
    private static object[] Arr(object value) { var a=value as object[]; Need(a!=null,"json-array"); return a; }
    private static string Str(object value) { var s=value as string; Need(s!=null,"json-string"); return s; }
    private static long Num(object value) { Need(value is int || value is long,"json-integer"); return Convert.ToInt64(value,CultureInfo.InvariantCulture); }
    private static bool Eq(object a,object b) { if(a==null || b==null)return a==b; if(a is int || a is long) return (b is int || b is long)&&Num(a)==Num(b); return a.Equals(b); }
    private static void Need(bool condition,string code) { if(!condition)throw new InvalidDataException("fixture:"+code); }
    private static string Digest(byte[] bytes) { using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","").ToLowerInvariant(); }
    private static string Hash(string value) { return Digest(Utf8.GetBytes(value)); }
    private static string Scope(string p) { return Hash(Path.GetFullPath(p).TrimEnd('\\').ToLowerInvariant()); }
    private static bool Same(string a,string b) { return String.Equals(Path.GetFullPath(a).TrimEnd('\\'),Path.GetFullPath(b).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase); }
    private static bool Shape(string s,string pattern) { return Regex.IsMatch(s,pattern,RegexOptions.CultureInvariant); }
    private static void Keys(Dictionary<string,object> d,params string[] keys) { Need(d.Count==keys.Length && keys.All(d.ContainsKey),"json-keys"); }
    private static bool Exists(string p) { try { File.GetAttributes(p); return true; } catch(FileNotFoundException){return false;} catch(DirectoryNotFoundException){return false;} }
    private static void Ancestors(string p)
    {
        string n=Path.GetFullPath(p);
        while(n!=null) {
            if(Exists(n)) Need((File.GetAttributes(n)&(FileAttributes.ReparsePoint|FileAttributes.Device))==0,"linked-ancestor");
            n=Path.GetDirectoryName(n);
        }
    }
    private static FixtureRecorderNative.Observation Inspect(string p,long max=MaxFile) { return FixtureRecorderNative.Inspect(p,max); }
    private byte[] PinnedBytes(string file,string sha,long max)
    {
        var proof=Inspect(file,max); Need(proof.Sha256==sha,"byte-pin");
        byte[] data=File.ReadAllBytes(file); Need(data.LongLength==proof.Size && Digest(data)==sha,"byte-readback"); return data;
    }
    private Dictionary<string,object> ReadJson(byte[] bytes) { Need(bytes.Length<=262144,"json-bound"); return Map(json.DeserializeObject(Utf8.GetString(bytes))); }
    private void WriteRaw(string p,byte[] bytes)
    {
        Need(bytes.Length<=262144,"receipt-bound"); Ancestors(Path.GetDirectoryName(p));
        using(var stream=new FileStream(p,FileMode.CreateNew,FileAccess.Write,FileShare.None)){stream.Write(bytes,0,bytes.Length);stream.Flush();}
    }
    private void Raw(string name,object body) { WriteRaw(Path.Combine(receiptRoot,name),FixtureReceiptData.Serialize(body)); }
    private string Artifact(string name)
    {
        Need(spec.Pins.ContainsKey(name),"unknown-artifact"); string file=Path.Combine(carrier,name);
        Need(Inspect(file).Sha256==spec.Pins[name],"artifact-digest");return file;
    }
    private static object ReadRegistry(string key,string name)
    {
        Need(key.StartsWith("HKCU/Software/",StringComparison.Ordinal),"registry-scope");
        using(var r=Registry.CurrentUser.OpenSubKey(key.Substring(5).Replace('/','\\'),false)) {
            if(r==null||!r.GetValueNames().Contains(name,StringComparer.Ordinal))return null;
            Need(r.GetValueKind(name)==RegistryValueKind.String,"registry-type");
            return r.GetValue(name,null,RegistryValueOptions.DoNotExpandEnvironmentNames);
        }
    }
    private Dictionary<string,object> Reg(string key,string name,string id)
    {
        string scope=Hash("{\"key\":\""+key+"\",\"value\":\""+name+"\"}");
        object value=ReadRegistry(key,name);
        if(value==null)return Obj("id",id,"scope_sha256",scope,"state","absent","type",null,"sha256",null);
        string version=Str(value);Need(Shape(version,@"\A[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,5}\z"),"registry-version");
        return Obj("id",id,"scope_sha256",scope,"state","present","type","REG_SZ","sha256",Hash("{\"type\":\"REG_SZ\",\"value\":\""+version+"\"}"));
    }
    private void ConfirmVersion(string version)
    {
        Mark("registration-read");
        var row=Reg(spec.RegistryKey,spec.RegistryValue,"install-version");
        if(started){Mark("registration-write");Raw("registration-"+step+".json",Obj("stage",step,"value",row));}
        Mark("registration-match");
        Need(version==null ? Eq(row["state"],"absent") : Eq(row["state"],"present") &&
             Eq(row["sha256"],Hash("{\"type\":\"REG_SZ\",\"value\":\""+version+"\"}")),"registration-state");
    }
    [DllImport("msi.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    private static extern uint MsiGetProductInfoExW(string product,string userSid,uint context,
        string property,StringBuilder value,ref uint length);
    private static MsiFixtureRegistration.Value ProductProperty(string product,uint context,string property)
    {
        // NULL SID queries the current caller; machine context also requires NULL.
        // Bounded output only. Never retry into a larger or unknown buffer.
        var buffer=new StringBuilder(64);uint length=64;
        uint code=MsiGetProductInfoExW(product,null,context,property,buffer,ref length);
        return new MsiFixtureRegistration.Value(code,code==0?buffer.ToString():null,length,property=="VersionString");
    }
    private void CheckMsiRegistration(bool old,bool current)
    {
        if(caseName!="MSI")return;
        Mark("msi-registration-query");string[] products={MsiFixtureRegistration.OldProduct,MsiFixtureRegistration.NewProduct};
        uint[] contexts={2,1,4};
        var rows=new List<MsiFixtureRegistration.Row>();
        foreach(string product in products)foreach(uint context in contexts)
            rows.Add(new MsiFixtureRegistration.Row(product,context,ProductProperty(product,context,"State"),
                ProductProperty(product,context,"VersionString"),ProductProperty(product,context,"AssignmentType")));
        // Persist actual bounded query results before rejecting during a started run.
        // The admission check is read-only and must not create a receipt.
        if(started){Mark("msi-registration-write");Raw("msi-registration-"+step+".json",Obj("stage",step,"rows",rows));}
        Mark("msi-registration-match");
        Need(MsiFixtureRegistration.Matches(rows.ToArray(),old,current),"msi-registration-state");
    }

    internal FixedRecorder(Action<string> update) { progress=update; }
    private void Admit()
    {
        // No write before complete fixed-case preflight. Approval is embedded
        // by the independently reviewed compile, not selected by a path.
        using(var resource=Assembly.GetExecutingAssembly().GetManifestResourceStream("FixedLifecycleApproval.json")) {
            Need(resource!=null && resource.Length>0 && resource.Length<=4096,"approval-resource");
            using(var output=new MemoryStream()){resource.CopyTo(output);approval=ReadJson(output.ToArray());}
        }
        Keys(approval,"schema","case","run_id","approved_sid","profile_sha256","windows_build","plan_sha256","policy_sha256");
        Need(Num(approval["schema"])==1,"approval-schema");caseName=Str(approval["case"]);
        Need(caseName=="EXE"||caseName=="MSI","case");spec=new Spec(caseName=="EXE");
        runId=Str(approval["run_id"]);sid=Str(approval["approved_sid"]);profileSha=Str(approval["profile_sha256"]);
        planSha=Str(approval["plan_sha256"]);policySha=Str(approval["policy_sha256"]);build=checked((int)Num(approval["windows_build"]));
        Need(Shape(runId,@"\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\z")&&Shape(sid,@"\AS-1-5-21-[0-9]+-[0-9]+-[0-9]+-[0-9]+\z")&&
             new[]{profileSha,planSha,policySha}.All(x=>Shape(x,@"\A[a-f0-9]{64}\z"))&&build>=22000&&build<=999999,"approval-shape");
        Need(Environment.Is64BitProcess&&Environment.UserInteractive&&FixtureRecorderNative.RequireStandardSid()==sid,"ordinary-token");
        using(var w=Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion",false))
        using(var s=Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Control\SystemInformation",false)){
            Need(w!=null&&s!=null&&Convert.ToString(w.GetValue("CurrentBuildNumber"),CultureInfo.InvariantCulture)==build.ToString(CultureInfo.InvariantCulture)&&
                 String.Equals(s.GetValue("SystemProductName") as string,"VirtualBox",StringComparison.Ordinal),"guest-identity");
        }
        Need(!NetworkInterface.GetAllNetworkInterfaces().Any(x=>x.OperationalStatus==OperationalStatus.Up&&x.NetworkInterfaceType!=NetworkInterfaceType.Loopback),"offline");
        carrier=Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
        var optical=new DriveInfo(Path.GetPathRoot(carrier));Need(optical.DriveType==DriveType.CDRom&&optical.VolumeLabel=="WQLIFECYCLE","optical-carrier");
        Ancestors(carrier);
        string profile=Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        Need(Scope(profile)==profileSha&&Same(local,Path.Combine(profile,"AppData","Local"))&&new DriveInfo(Path.GetPathRoot(local)).DriveType==DriveType.Fixed,"profile");
        Ancestors(local);lab=Path.Combine(local,spec.Lab);
        paths.Add("install",Path.Combine(local,"Programs",spec.Id));
        paths.Add("installer-state",caseName=="EXE"?Path.Combine(local,"AppWrap","State",spec.Id):Path.Combine(lab,"InstallerState"));
        paths.Add("user-state",Path.Combine(lab,spec.User));paths.Add("portable-old",Path.Combine(lab,"PortableOld"));paths.Add("portable-new",Path.Combine(lab,"PortableNew"));
        foreach(string name in spec.Pins.Keys)Artifact(name);
        if(caseName=="EXE"){
            byte[] key=PinnedBytes(Path.Combine(carrier,"synthetic-public-key.txt"),"eb54b2ad6d773f56e6d0ed51922961af7009add1b617706031e5b99bead810ea",64);
            publicKey=Utf8.GetString(key);Need(Shape(publicKey,@"\A[a-f0-9]{64}\z"),"public-key");
        }
        plan=ReadJson(PinnedBytes(Path.Combine(carrier,"plan.json"),planSha,262144));
        policy=ReadJson(PinnedBytes(Path.Combine(carrier,"lifecycle-policy.json"),policySha,262144));
        var cand=Map(plan["candidate"]);Need(Num(plan["schema"])==1&&Eq(cand["project"],spec.Id)&&Eq(cand["commit"],SourceCommit)&&Eq(cand["tree"],SourceTree),"plan-source");
        Need(Num(policy["schema"])==1&&Eq(policy["plan_sha256"],planSha)&&Eq(policy["fixture_id"],spec.Id)&&Eq(policy["run_id"],runId)&&
             Eq(policy["classification"],"synthetic")&&Eq(policy["installer_format"],spec.Format)&&Eq(policy["portable_format"],"zip")&&
             Eq(policy["platform"],"windows-11-x64")&&Eq(policy["windows_build"],build)&&Eq(policy["token"],"ordinary"),"policy-identity");
        var packages=Map(policy["packages"]);
        Need(Eq(packages["baseline"],spec.Baseline)&&Eq(packages["candidate"],spec.Candidate)&&Eq(packages["portable"],spec.Portable)&&
             Eq(packages["baseline_payload"],spec.OldPayload)&&Eq(packages["candidate_payload"],spec.NewPayload)&&Eq(packages["portable_payload"],spec.NewPayload),"policy-artifacts");
        var artifacts=Arr(plan["artifacts"]);Need(artifacts.Length==spec.Pins.Count,"plan-artifact-count");
        foreach(string name in spec.Pins.Keys){
            var matches=artifacts.Select(Map).Where(x=>Eq(x["name"],name)).ToArray();Need(matches.Length==1,"plan-artifact");
            var proof=Inspect(Artifact(name));Need(Eq(matches[0]["sha256"],proof.Sha256)&&Eq(matches[0]["size"],proof.Size),"plan-artifact-bytes");
        }
        Need(Eq(policy["installed_payload_path"],"LabFixture.exe")&&Eq(policy["portable_payload_path"],"App/LabFixture.exe"),"policy-image");
        var stages=Arr(policy["stages"]);Need(stages.Length==Stages.Length,"policy-stages");
        for(int i=0;i<Stages.Length;i++){
            var stage=Map(stages[i]);Need(Eq(stage["id"],Stages[i]),"stage-order");
            var roots=Map(stage["roots"]);Keys(roots,Roles);
            foreach(string role in Roles)Need(Eq(Map(roots[role])["scope_sha256"],Scope(paths[role])),"role-scope");
        }
        var reg=Arr(policy["registry_scope"]);Need(reg.Length==1,"registry-scope-count");
        var r=Map(reg[0]);Need(Eq(r["id"],"install-version")&&Eq(r["key"],spec.RegistryKey)&&Eq(r["value"],spec.RegistryValue)&&Eq(r["retention"],"owned-registration"),"registry-scope");
        Need(Shape(Str(Map(plan["environment"])["id"]),@"\A[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\z"),"environment-id");
        receiptRoot=Path.Combine(local,"QualificationLifecycleRecorder-"+caseName+"-"+runId);
        Ancestors(receiptRoot);Need(!Exists(receiptRoot)&&!Exists(lab),"fixture-root-exists");
        foreach(string role in Roles){Ancestors(paths[role]);Need(!Exists(paths[role]),"before-root-exists");}
        NoFixtureProcess();ConfirmVersion(null);CheckMsiRegistration(false,false);
    }
    private Dictionary<string,object> Roots()
    {
        long budget=SnapshotLimit;int count=0;var roots=Obj();
        foreach(string role in Roles){
            Mark("roots-"+role);
            roots.Add(role,FixtureReceiptData.Snapshot(paths[role],ref budget,ref count,
                detail=>Mark("roots-"+role+"-"+detail)));
        }
        Mark("roots-complete");return roots;
    }
    private bool StageMatches(int ordinal,Dictionary<string,object> roots,Dictionary<string,object> registry)
    {
        return FixtureReceiptData.StageMatches(Map(Arr(policy["stages"])[ordinal]),roots,registry);
    }
    private sealed class Owned : IDisposable
    {
        internal readonly Process Handle;internal readonly FixtureOwnedProcessIdentity Identity;internal readonly Dictionary<string,object> Proof;
        internal Owned(Process handle,FixtureOwnedProcessIdentity identity,Dictionary<string,object> proof){Handle=handle;Identity=identity;Proof=proof;}
        public void Dispose(){Identity.Dispose();Handle.Dispose();}
    }
    private void NoFixtureProcess()
    {
        Mark("no-fixture-process");var ps=Process.GetProcessesByName("LabFixture");foreach(var p in ps)p.Dispose();Need(ps.Length==0,"unexpected-fixture-process");
    }
    private string Image(string role){return Path.Combine(paths[role],role=="install"?"LabFixture.exe":@"App\LabFixture.exe");}
    private static string ImageRelative(string role){return role=="install"?"LabFixture.exe":"App/LabFixture.exe";}
    private Owned WaitOwned(string role,string digest,string version,Process launched=null)
    {
        var until=Stopwatch.StartNew();string expected=Image(role);
        string title="Qualification Lifecycle "+version+" "+(role=="install"?"installed":role)+" | state verified";
        Process observed=launched;FixtureOwnedProcessIdentity identity=null;bool transferred=false;
        try{
            while(until.ElapsedMilliseconds<20000){
                Mark("wait-owned-enumerate");var ps=Process.GetProcessesByName("LabFixture");Process keep=null;
                try{
                    Need(ps.Length<=1,"multiple-owned-instances");
                    if(observed==null && ps.Length==1){observed=ps[0];keep=observed;}
                    if(observed!=null){
                        Mark("wait-owned-pid");int pid=observed.Id;
                        Need(ps.Length==0||ps[0].Id==pid,"ambiguous-fixture-process");
                        if(identity==null)identity=new FixtureOwnedProcessIdentity(pid,expected,sid,Mark);
                        Mark("wait-owned-active");Need(identity.IsActive()&&!observed.HasExited,"owned-exited-before-window");
                        Mark("wait-owned-image");Need(Inspect(expected).Sha256==digest,"running-image-digest");
                        Mark("wait-owned-refresh");observed.Refresh();
                        Mark("wait-owned-window");IntPtr window=observed.MainWindowHandle;
                        // Only a missing window or empty initial title is a readiness
                        // wait, never a path/SID/image/access/instance error.
                        if(window!=IntPtr.Zero){
                            Mark("wait-owned-title");string actual=observed.MainWindowTitle;
                            if(actual.Length!=0){
                                Need(actual==title,"unexpected-owned-window-title");
                                Mark("wait-owned-proof");
                                var proof=Obj("pid",pid,"creation",identity.Creation,"role",role,"image",ImageRelative(role),"sha256",digest);
                                transferred=true;Mark("wait-owned-complete");return new Owned(observed,identity,proof);
                            }
                        }
                    }
                }finally{foreach(var p in ps)if(p!=keep)p.Dispose();}
                Thread.Sleep(250);
            }
            Mark("wait-owned-timeout");throw new InvalidDataException("fixture:required-owned-window-not-observed");
        }finally{if(!transferred){if(identity!=null)identity.Dispose();if(observed!=null)observed.Dispose();}}
    }
    private Owned StartOwned(string role,string digest,string version)
    {
        Mark("start-owned-before");NoFixtureProcess();Mark("start-owned-image");string path=Image(role);Need(Inspect(path).Sha256==digest,"launch-image");
        Mark("start-owned-launch");var p=Process.Start(new ProcessStartInfo(path){UseShellExecute=false,WorkingDirectory=Path.GetDirectoryName(path)});
        Need(p!=null,"fixture-launch");Mark("start-owned-observe");
        // Use the exact Process.Start child, not a second newly opened Process
        // instance. WaitOwned takes ownership of this handle, even on failure.
        var owned=WaitOwned(role,digest,version,p);Mark("start-owned-complete");return owned;
    }
    private bool Active(Owned owned)
    {
        Mark("active-owned-identity");var p=owned.Handle;
        return Eq(owned.Proof["pid"],p.Id)&&owned.Identity.Pid==p.Id&&
            Eq(owned.Proof["creation"],owned.Identity.Creation)&&owned.Identity.IsActive();
    }
    private Dictionary<string,object> ExitOwned(Owned owned)
    {
        var termination=owned.Identity.WaitForTermination(20000,Mark);uint code=termination.ExitCode;
        var row=Obj("process",owned.Proof,"exit_code",code);
        Raw("process-exit-"+step+".json",Obj("process",owned.Proof,"exit_code",code,"exit_time",termination.ExitTime));
        owned.Dispose();Need(code==0,"owned-nonzero-exit");Mark("owned-exit-complete");return row;
    }
    private Dictionary<string,object> CloseOwned(Owned owned)
    {
        ConfirmActiveStage(owned);Mark("owned-close-window");Need(owned.Handle.CloseMainWindow(),"owned-close-veto");
        return ExitOwned(owned);
    }
    private static string Quoted(string value) { Need(!value.Contains("\"")&&!value.Contains("\r")&&!value.Contains("\n"),"fixed-argument");return "\""+value+"\""; }
    private sealed class Capture
    {
        internal volatile bool Overflow;
        // Capture exact raw redirected bytes up to the hard bound; thereafter
        // drain, mark overflow and stop the run. Never kill the process.
        internal void Run(Stream stream,string path)
        {
            using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read)){
                var buffer=new byte[4096];long count=0;int read;
                while((read=stream.Read(buffer,0,buffer.Length))>0){
                    int keep=(int)Math.Min(read,Math.Max(0,LogLimit-count));
                    if(keep>0)output.Write(buffer,0,keep);
                    count+=keep;if(keep!=read)Overflow=true;
                }
            }
        }
    }
    private enum Operation { Baseline,Upgrade,Uninstall }
    private int RunOperation(Operation operation)
    {
        Mark("operation-prepare");
        // Construct commands solely from the fixed enum and exact byte-pinned
        // package or owned uninstaller. No shell, script, alternate path or
        // caller-supplied arguments.
        string file,args,log;
        bool upgrade=operation==Operation.Upgrade,remove=operation==Operation.Uninstall;
        string package=Artifact(upgrade||remove?spec.Candidate:spec.Baseline);
        if(caseName=="EXE"){
            if(remove){
                string raw=Str(ReadRegistry(spec.RegistryKey,"UninstallString"));
                Match match=Regex.Match(raw,@"\A""([^""]+)""(?:\s+.*)?\z");
                Need(match.Success&&match.Index==0,"uninstall-registration");file=match.Groups[1].Value;
                Need(Same(Path.GetDirectoryName(file),paths["installer-state"])&&Path.GetFileName(file)=="uninstall-2e060db982cd6877bd471715180c325e.exe"&&Inspect(file).Sha256==spec.Pins[spec.Candidate],"uninstaller-scope-and-hash");
                args="--cli uninstall --app-id "+spec.Id+" --scope user --silent --json";
            }else{
                file=package;args="--cli install "+Quoted(package)+" --scope user --trusted-key "+publicKey+
                    (upgrade?" --silent-update --json":" --no-launch --silent --json");
            }
            log=Path.Combine(receiptRoot,step+".appwrap.log");
            args+=" --log "+Quoted(log);
        }else{
            file=Path.Combine(Environment.SystemDirectory,"msiexec.exe");Ancestors(file);Need(File.Exists(file),"system-msiexec");
            log=Path.Combine(receiptRoot,step+".msi.log");
            args=(remove?"/x ":"/i ")+Quoted(package)+" /qn /norestart /L*v "+Quoted(log);
        }
        string stdout=Path.Combine(receiptRoot,step+".stdout"),stderr=Path.Combine(receiptRoot,step+".stderr");
        var si=new ProcessStartInfo(file,args){UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true,CreateNoWindow=true,WorkingDirectory=receiptRoot};
        Mark("operation-launch");using(var p=Process.Start(si)){
            Need(p!=null,"operation-launch");var outCapture=new Capture();var errCapture=new Capture();
            // LongRunning uses dedicated background readers; the UI isn't blocked.
            var t1=Task.Factory.StartNew(()=>outCapture.Run(p.StandardOutput.BaseStream,stdout),TaskCreationOptions.LongRunning);
            var t2=Task.Factory.StartNew(()=>errCapture.Run(p.StandardError.BaseStream,stderr),TaskCreationOptions.LongRunning);
            var watch=Stopwatch.StartNew();
            Mark("operation-wait");while(!p.WaitForExit(250)){
                Need(watch.ElapsedMilliseconds<120000,"operation-timeout");
                Need(!outCapture.Overflow&&!errCapture.Overflow&&!t1.IsFaulted&&!t2.IsFaulted,"capture-bound-or-io");
                if(Exists(log))Need(new FileInfo(log).Length<=LogLimit,"native-log-bound");
            }
            Mark("operation-exit");int code=p.ExitCode;Raw(step+".operation.json",Obj("stage",step,"process_id",p.Id,"exit_code",code));
            Need(Task.WaitAll(new[]{t1,t2},5000)&&!outCapture.Overflow&&!errCapture.Overflow,"capture-bound-or-timeout");
            if(Exists(log))Need(new FileInfo(log).Length<=LogLimit,"native-log-bound");
            Need(code==0,"operation-nonzero-exit");Mark("operation-complete");return code;
        }
    }
    private void Extract()
    {
        Mark("portable-extract");
        string file=Artifact(spec.Portable);string dest=paths["portable-old"];
        Ancestors(dest);Ancestors(paths["portable-new"]);Need(!Exists(dest)&&!Exists(paths["portable-new"]),"portable-existing");
        Directory.CreateDirectory(dest);Directory.CreateDirectory(Path.Combine(dest,"App"));Directory.CreateDirectory(Path.Combine(dest,"Data"));
        var expected=new Dictionary<string,string>(StringComparer.Ordinal){{"App/",null},{"Data/",null},{"App/LabFixture.exe",spec.Pins[spec.NewPayload]},
            {"Data/document.txt",Hash(Doc)},{"Data/settings.txt",Hash(Setting)},{"PortableMarker.txt",Hash(Marker)}};
        var seen=new HashSet<string>(StringComparer.Ordinal);
        using(var zip=ZipFile.OpenRead(file)){
            Need(zip.Entries.Count==expected.Count,"zip-inventory");
            foreach(var entry in zip.Entries){
                string name=entry.FullName;Need(expected.ContainsKey(name)&&seen.Add(name),"zip-entry");
                if(name.EndsWith("/",StringComparison.Ordinal)){Need(entry.Length==0,"zip-directory-content");continue;}
                Need(entry.Length>0&&entry.Length<=65536,"zip-entry-size");
                string target=Path.Combine(dest,name.Replace('/','\\'));Ancestors(target);
                using(var input=entry.Open())
                using(var output=new FileStream(target,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    var buffer=new byte[4096];long count=0;int n;
                    while((n=input.Read(buffer,0,buffer.Length))>0){count+=n;Need(count<=entry.Length,"zip-expand-bound");output.Write(buffer,0,n);}
                    Need(count==entry.Length,"zip-short-member");
                }
                Need(Inspect(target,65536).Sha256==expected[name],"zip-content-hash");
            }
        }
        Artifact(spec.Portable);
    }
    private static Dictionary<string,object> Processes(object[] begins,object[] active,object[] exits){return Obj("started",begins,"active",active,"exited",exits);}
    private static object[] None(){return new object[0];}
    private static object[] One(object item){return new[]{item};}
    private void ConfirmActiveStage(Owned held)
    {
        if(held==null){NoFixtureProcess();return;}
        Need(Active(held),"active-stage-identity");Mark("active-stage-process-count");
        var processes=Process.GetProcessesByName("LabFixture");try{Need(processes.Length==1&&processes[0].Id==held.Identity.Pid,"ambiguous-active-stage");}finally{foreach(var p in processes)p.Dispose();}
        Mark("active-stage-window");held.Handle.Refresh();Need(held.Handle.MainWindowHandle!=IntPtr.Zero,"active-stage-window");
        Mark("active-stage-image");Need(Inspect(Image(Str(held.Proof["role"]))).Sha256==Str(held.Proof["sha256"]),"active-stage-image");
    }
    private void Record(int ordinal,string package,object exit,Dictionary<string,object> proc,Owned held=null)
    {
        Mark("record-active-before");ConfirmActiveStage(held);
        Mark("record-roots");var roots=Roots();Mark("record-active-after");ConfirmActiveStage(held);
        Mark("record-registry");var reg=Reg(spec.RegistryKey,spec.RegistryValue,"install-version");
        Mark("record-package");var packageHash=Inspect(Artifact(package)).Sha256;
        Mark("record-data");var data=Obj("schema",1,"tool","installer-portable-lifecycle","fixture_id",spec.Id,"environment_id",Map(plan["environment"])["id"],
            "windows_build",build,"platform","windows-11-x64","token","ordinary","plan_sha256",planSha,"policy_sha256",policySha,
            "run_id",runId,"stage",Stages[ordinal],"sequence",ordinal+1,"classification","synthetic","operation",Operations[ordinal],
            "package_sha256",packageHash,"operation_exit_code",exit,"roots",roots,"registry",One(reg),"processes",proc);
        string name="receipt-"+step+".json";Mark("record-serialize");byte[] bytes=FixtureReceiptData.Serialize(data);
        Mark("record-write");WriteRaw(Path.Combine(receiptRoot,name),bytes);Mark("record-readback");var info=Inspect(Path.Combine(receiptRoot,name),262144);
        Mark("record-policy");bool match=StageMatches(ordinal,roots,reg);
        receipts.Add(Obj("stage",step,"status",match?"observed":"failed","receipt",Obj("name",name,"size",info.Size,"sha256",info.Sha256)));
        Need(match,"stage-policy-mismatch");Mark("record-complete");
    }
    private string Index()
    {
        Mark("index-serialize-write");
        const string name="lifecycle-observations.json";
        Raw(name,Obj("schema",1,"plan_sha256",planSha,"policy_sha256",policySha,"run_id",runId,"receipts",receipts));
        Mark("index-readback");return Inspect(Path.Combine(receiptRoot,name),262144).Sha256;
    }
    private void Step(int ordinal){step=Stages[ordinal];checkpoints.Clear();checkpointsDropped=0;Mark("stage-start");progress((ordinal+1).ToString(CultureInfo.InvariantCulture)+"/6 "+step);}
    internal string Run()
    {
        Owned old=null,replacement=null,first=null,second=null;
        try{
            Mark("admission");Admit();Mark("admission-complete");Directory.CreateDirectory(receiptRoot);Directory.CreateDirectory(lab);started=true;
            WriteRaw(Path.Combine(lab,"Owner.txt"),Utf8.GetBytes("QualificationLifecycleOwner-v1\nSID="+sid+"\nPROFILE-SHA256="+profileSha));
            Step(0);CheckMsiRegistration(false,false);Record(0,spec.Baseline,null,Processes(None(),None(),None()));
            Step(1);Mark("baseline-operation");int code=RunOperation(Operation.Baseline);ConfirmVersion("1.0.0");CheckMsiRegistration(true,false);NoFixtureProcess();
            Mark("create-user-state");Ancestors(paths["user-state"]);Need(!Exists(paths["user-state"]),"existing-user-state");Directory.CreateDirectory(paths["user-state"]);
            Mark("write-document");WriteRaw(Path.Combine(paths["user-state"],"document.txt"),Utf8.GetBytes(Doc));
            Mark("write-settings");WriteRaw(Path.Combine(paths["user-state"],"settings.txt"),Utf8.GetBytes(Setting));
            Mark("start-owned");old=StartOwned("install",spec.Pins[spec.OldPayload],"1.0.0");
            Record(1,spec.Baseline,code,Processes(One(old.Proof),One(old.Proof),None()),old);
            Step(2);
            if(caseName=="MSI")while((DateTime.UtcNow-DateTime.FromFileTimeUtc(old.Identity.Creation)).TotalSeconds<65){Need(Active(old),"predecessor-exited-before-restart-window");Thread.Sleep(250);}
            ConfirmActiveStage(old);Mark("upgrade-operation");code=RunOperation(Operation.Upgrade);
            var oldExit=ExitOwned(old);old=null;
            // Observe actual replacement only. Never manually launch it.
            replacement=WaitOwned("install",spec.Pins[spec.NewPayload],"2.0.0");
            Need(Num(replacement.Proof["creation"])>Num(Map(oldExit["process"])["creation"]),"replacement-not-distinct");
            ConfirmVersion("2.0.0");CheckMsiRegistration(false,true);
            Record(2,spec.Candidate,code,Processes(One(replacement.Proof),One(replacement.Proof),One(oldExit)),replacement);
            Step(3);ConfirmActiveStage(replacement);Mark("uninstall-operation");code=RunOperation(Operation.Uninstall);
            var exited=ExitOwned(replacement);replacement=null;Thread.Sleep(3000);NoFixtureProcess();ConfirmVersion(null);CheckMsiRegistration(false,false);
            Record(3,spec.Candidate,code,Processes(None(),None(),One(exited)));
            Step(4);Extract();first=StartOwned("portable-old",spec.Pins[spec.NewPayload],"2.0.0");
            var firstProof=first.Proof;var firstExit=CloseOwned(first);first=null;NoFixtureProcess();ConfirmVersion(null);CheckMsiRegistration(false,false);
            Record(4,spec.Portable,firstExit["exit_code"],Processes(One(firstProof),None(),One(firstExit)));
            Step(5);Ancestors(paths["portable-old"]);Ancestors(paths["portable-new"]);Need(!Exists(paths["portable-new"]),"portable-target-exists");
            Directory.Move(paths["portable-old"],paths["portable-new"]);Need(!Exists(paths["portable-old"]),"old-path-remains");
            second=StartOwned("portable-new",spec.Pins[spec.NewPayload],"2.0.0");
            var secondProof=second.Proof;Need(Num(secondProof["creation"])>Num(firstProof["creation"]),"portable-process-not-distinct");
            var secondExit=CloseOwned(second);second=null;NoFixtureProcess();ConfirmVersion(null);CheckMsiRegistration(false,false);
            Record(5,spec.Portable,secondExit["exit_code"],Processes(One(secondProof),None(),One(secondExit)));
            return "Six actual scoped receipts recorded. Independent review REQUIRED. Index SHA-256: "+Index();
        }catch(Exception ex){
            string code=ex.Message.StartsWith("fixture:",StringComparison.Ordinal)&&Shape(ex.Message,@"\Afixture:[a-z0-9-]{1,80}\z")?ex.Message.Substring(8):"operation-or-io-failed";
            string failedSubstage=substage;string errorType=ex.GetType().Name;
            if(!Shape(errorType,@"\A[A-Za-z][A-Za-z0-9_]{0,79}\z"))errorType="Exception";
            string hresult="0x"+ex.HResult.ToString("X8",CultureInfo.InvariantCulture);var win32=ex as Win32Exception;
            string digest="No index";
            if(started){
                try{Raw("failure.json",Obj("stage",step,"classification","synthetic","outcome","incomplete","receipt_count",receipts.Count,"code",code,"substage",failedSubstage,"exception_type",errorType,"hresult",hresult,"win32_code",win32==null?(object)null:win32.NativeErrorCode,"checkpoints_dropped",checkpointsDropped,"checkpoints",checkpoints.ToArray()));}catch{}
                try{digest="Partial index SHA-256: "+Index();}catch{}
            }
            return "INCOMPLETE: "+step+" / "+code+" / "+failedSubstage+" / "+errorType+" "+hresult+". Preserve guest and evidence; no retry. "+digest;
        }finally{foreach(var p in new[]{old,replacement,first,second})if(p!=null)p.Dispose();}
    }
}

internal static class FixedLifecycleRecorder
{
    [STAThread]
    private static void Main()
    {
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        var window=new Form{Text="Fixed Synthetic Lifecycle Recorder",Width=690,Height=320,StartPosition=FormStartPosition.CenterScreen};
        var status=new Label{Dock=DockStyle.Fill,Padding=new System.Windows.Forms.Padding(20),Text="ONE SHOT: run the independently approved synthetic case on the approved offline standard-user guest only. Review the resulting receipts independently.",AutoEllipsis=false};
        var button=new Button{Dock=DockStyle.Bottom,Height=60,Text="Run approved synthetic case"};
        bool busy=false;window.FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};window.Controls.Add(status);window.Controls.Add(button);
        button.Click+=(s,e)=>{
            if(busy)return;busy=true;button.Enabled=false;
            Task.Factory.StartNew(()=>{
                var recorder=new FixedRecorder(message=>window.BeginInvoke(new Action(()=>status.Text=message)));
                string result=recorder.Run();
                window.BeginInvoke(new Action(()=>{status.Text=result;busy=false;button.Text="Completed — close and review";}));
            },TaskCreationOptions.LongRunning);
        };
        Application.Run(window);
    }
}
