// SPDX-License-Identifier: MIT
// Fixed non-media Windows Job Object console-flag diagnostic. No arbitrary PID
// or executable input. Only this executable and its own anonymous jobs are used.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;

internal static class ConsoleJobDiagnostic {
 const uint CREATE_SUSPENDED=4, CREATE_NO_WINDOW=0x08000000, DETACHED_PROCESS=8;
 const uint QUERY_SYNC=0x101000, STOP_CODE=0x5151;
 const uint WAIT_OBJECT_0=0, WAIT_TIMEOUT=258;
 [StructLayout(LayoutKind.Sequential)] struct BasicLimits {
  public long ProcessTime,JobTime; public uint Flags;
  public UIntPtr MinWorkingSet,MaxWorkingSet; public uint ActiveLimit; public UIntPtr Affinity; public uint Priority,Scheduling;
 }
 [StructLayout(LayoutKind.Sequential)] struct IoCounters { public ulong A,B,C,D,E,F; }
 [StructLayout(LayoutKind.Sequential)] struct ExtendedLimits {
  public BasicLimits Basic; public IoCounters Io; public UIntPtr A,B,C,D;
 }
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Startup {
  public int Size; public string Reserved,Desktop,Title; public uint X,Y,XSize,YSize,XCount,YCount,Fill,Flags;
  public ushort Show,Reserved2Count; public IntPtr Reserved2,StdIn,StdOut,StdErr;
 }
 [StructLayout(LayoutKind.Sequential)] struct ProcessInfo { public IntPtr Process,Thread; public uint Pid,Tid; }
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern IntPtr CreateJobObjectW(IntPtr attr,string name);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool SetInformationJobObject(IntPtr j,int cls,ref ExtendedLimits d,uint n);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool QueryInformationJobObject(IntPtr j,int cls,[Out] byte[] d,uint n,out uint returned);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr j,IntPtr p);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool IsProcessInJob(IntPtr p,IntPtr j,out bool member);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateJobObject(IntPtr j,uint code);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateProcess(IntPtr p,uint code);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern bool CreateProcessW(string app,StringBuilder cmd,IntPtr pa,IntPtr ta,bool inherit,uint flags,IntPtr env,string cwd,ref Startup s,out ProcessInfo p);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint ResumeThread(IntPtr t);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr p,uint ms);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint GetProcessId(IntPtr p);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetProcessTimes(IntPtr p,out long creation,out long exit,out long kernel,out long user);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetExitCodeProcess(IntPtr p,out uint code);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern bool QueryFullProcessImageNameW(IntPtr p,uint flags,StringBuilder path,ref uint size);
 [DllImport("kernel32.dll",SetLastError=true)] static extern IntPtr OpenProcess(uint access,bool inherit,uint pid);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool CloseHandle(IntPtr h);
 static string Self { get { return Path.GetFullPath(typeof(ConsoleJobDiagnostic).Assembly.Location); } }
 static string Root { get { return Path.GetDirectoryName(Self); } }
 static void Require(bool value,string reason) { if(!value) throw new InvalidOperationException(reason); }
 static string Hash(string p) {
  using(var f=new FileStream(p,FileMode.Open,FileAccess.Read,FileShare.Read))
  using(var sha=SHA256.Create()) return BitConverter.ToString(sha.ComputeHash(f)).Replace("-","").ToLowerInvariant();
 }
 static void OrdinaryDirectory(string path) {
  for(DirectoryInfo d=new DirectoryInfo(path);d!=null;d=d.Parent)
   Require(d.Exists&&(d.Attributes&FileAttributes.ReparsePoint)==0,"nonordinary-scratch");
 }
 static string Scope(string nonce) {
  Guid g; Require(Guid.TryParseExact(nonce,"N",out g)&&g.ToString("N")==nonce,"invalid-nonce");
  string path=Path.Combine(Root,nonce);
  Require(Path.GetDirectoryName(path)==Root,"invalid-scope"); OrdinaryDirectory(path); return path;
 }
 static string EventName(string nonce,string suffix) { return @"Local\FixedConsoleJobDiagnostic-"+nonce+"-"+suffix; }
 static uint Flag(string mode) {
  Require(mode=="no-window"||mode=="detached","invalid-mode");
  return mode=="no-window"?CREATE_NO_WINDOW:DETACHED_PROCESS;
 }
 static ProcessInfo Launch(string role,string mode,string nonce,bool suspended) {
  Require(role=="parent"||role=="descendant","invalid-role"); uint flags=Flag(mode)|(suspended?CREATE_SUSPENDED:0);
  var start=new Startup{Size=Marshal.SizeOf(typeof(Startup))}; ProcessInfo p;
  Require(CreateProcessW(Self,new StringBuilder("\""+Self+"\" "+role+" "+mode+" "+nonce),IntPtr.Zero,IntPtr.Zero,false,flags,IntPtr.Zero,Root,ref start,out p),"create-fixed-process");
  return p;
 }
 static bool Live(IntPtr p) { return p!=IntPtr.Zero&&WaitForSingleObject(p,0)==WAIT_TIMEOUT; }
 static bool Member(IntPtr p,IntPtr job) { bool m; return p!=IntPtr.Zero&&IsProcessInJob(p,job,out m)&&m; }
 static uint Active(IntPtr job) {
  byte[] b=new byte[48];uint n;
  Require(QueryInformationJobObject(job,1,b,(uint)b.Length,out n)&&n==48,"job-accounting-unknown");return BitConverter.ToUInt32(b,40);
 }
 static uint[] Members(IntPtr job) {
  byte[] b=new byte[8+16*8];uint n;
  Require(QueryInformationJobObject(job,3,b,(uint)b.Length,out n)&&n>=8&&n<=b.Length,"job-list-unknown");
  uint assigned=BitConverter.ToUInt32(b,0),listed=BitConverter.ToUInt32(b,4);
  Require(assigned==listed&&listed<=16&&n>=8+8*listed,"job-list-incomplete");
  var list=new List<uint>();
  for(int i=0;i<listed;i++){ulong id=BitConverter.ToUInt64(b,8+8*i);Require(id>0&&id<=uint.MaxValue,"invalid-job-id");list.Add((uint)id);}
  Require(list.Distinct().Count()==list.Count,"duplicate-job-member");return list.OrderBy(x=>x).ToArray();
 }
 static string Image(IntPtr p,uint pid,long earliest,IntPtr job) {
  Require(Live(p)&&GetProcessId(p)==pid&&Member(p,job),"exact-live-membership");
  long c,e,k,u;Require(GetProcessTimes(p,out c,out e,out k,out u)&&c>=earliest,"exact-creation");
  uint n=32768;var path=new StringBuilder((int)n);
  Require(QueryFullProcessImageNameW(p,0,path,ref n)&&n>0&&n==path.Length&&n<32768,"image-unknown");
  Require(Live(p)&&Member(p,job),"member-changed");
  return path.ToString();
 }
 static bool Expected(IntPtr p,uint pid,long earliest,IntPtr job,string hash) {
  return String.Equals(Image(p,pid,earliest,job),Self,StringComparison.OrdinalIgnoreCase)&&Hash(Self)==hash;
 }
 static void WriteNew(string path,string body) {
  using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read))
  using(var w=new StreamWriter(f,new UTF8Encoding(false))){w.Write(body);w.Flush();f.Flush(true);}
 }
 static int ChildRole(string role,string mode,string nonce) {
  string scope=Scope(nonce);Flag(mode);
  using(var ready=EventWaitHandle.OpenExisting(EventName(nonce,"ready")))
  using(var launch=EventWaitHandle.OpenExisting(EventName(nonce,"launch")))
  using(var stop=EventWaitHandle.OpenExisting(EventName(nonce,"stop"))){
   if(role=="descendant"){Require(ready.Set(),"descendant-ready");return stop.WaitOne(12000)?0:98;}
   Require(role=="parent","invalid-role");
   var child=Launch("descendant",mode,nonce,false);
   try{
    Require(child.Process!=IntPtr.Zero&&child.Thread!=IntPtr.Zero&&child.Pid!=0,"child-launch-identity");
    WriteNew(Path.Combine(scope,"descendant-id.txt"),child.Pid.ToString(System.Globalization.CultureInfo.InvariantCulture));
    Require(launch.Set(),"parent-launch-ready");
    return stop.WaitOne(12000)?0:98;
   }finally{
    if(child.Thread!=IntPtr.Zero)CloseHandle(child.Thread);if(child.Process!=IntPtr.Zero)CloseHandle(child.Process);
   }
  }
 }
 sealed class Observation {
  public string Mode,Failure;
  public int BeforeResumeCount,Active,Listed,ExpectedMembers,ConsoleHelpers,UnknownMembers,RetainedSignaledCount;
  public uint? ParentExitCode,DescendantExitCode,FinalActive;
  public int? FinalListed;
  public bool ParentExact,DescendantExact,StableMembership,CleanupProven,StopIssued;
  public string[] HelperImageSha256;
 }
 static Observation RunCase(string mode,string hash) {
  var result=new Observation{Mode=mode,Failure=null,HelperImageSha256=new string[0]};
  string nonce=Guid.NewGuid().ToString("N"),scope=Path.Combine(Root,nonce);
  Require(!Directory.Exists(scope)&&!File.Exists(scope),"scratch-collision");Directory.CreateDirectory(scope);Scope(nonce);
  var held=new List<IntPtr>();IntPtr job=IntPtr.Zero;ProcessInfo parent=new ProcessInfo();IntPtr descendantHandle=IntPtr.Zero;bool assigned=false;
  bool a,b,c;
  using(var ready=new EventWaitHandle(false,EventResetMode.ManualReset,EventName(nonce,"ready"),out a))
  using(var launch=new EventWaitHandle(false,EventResetMode.ManualReset,EventName(nonce,"launch"),out b))
  using(var stop=new EventWaitHandle(false,EventResetMode.ManualReset,EventName(nonce,"stop"),out c)){
   try{
    Require(a&&b&&c,"event-collision");
    job=CreateJobObjectW(IntPtr.Zero,null);Require(job!=IntPtr.Zero&&job!=new IntPtr(-1),"create-owned-job");
    var limits=new ExtendedLimits{Basic=new BasicLimits{Flags=0x2000}};
    Require(SetInformationJobObject(job,9,ref limits,(uint)Marshal.SizeOf(typeof(ExtendedLimits))),"set-kill-on-job-close");
    byte[] actual=new byte[144];uint rn;
    Require(QueryInformationJobObject(job,9,actual,(uint)actual.Length,out rn)&&rn==144&&BitConverter.ToUInt32(actual,16)==0x2000,"job-limit-proof");
    long earliest=DateTime.UtcNow.ToFileTimeUtc();
    parent=Launch("parent",mode,nonce,true);
    Require(parent.Process!=IntPtr.Zero&&parent.Thread!=IntPtr.Zero&&parent.Pid!=0,"parent-launch-identity");
    Require(AssignProcessToJobObject(job,parent.Process),"assign-owned-parent");assigned=true;
    uint[] initial=Members(job);result.BeforeResumeCount=checked((int)Active(job));
    Require(initial.Length==1&&initial[0]==parent.Pid&&result.BeforeResumeCount==1&&Expected(parent.Process,parent.Pid,earliest,job,hash),"exact-single-suspended-parent");
    result.ParentExact=true;
    Require(ResumeThread(parent.Thread)==1,"resume-exact-parent");CloseHandle(parent.Thread);parent.Thread=IntPtr.Zero;
    var timer=Stopwatch.StartNew();
    while(!(ready.WaitOne(0)&&launch.WaitOne(0))&&timer.ElapsedMilliseconds<4000){
     Require(Live(parent.Process),"parent-exited-before-ready");Thread.Sleep(15);
    }
    Require(ready.WaitOne(0)&&launch.WaitOne(0)&&Live(parent.Process)&&timer.ElapsedMilliseconds<4000,"bounded-ready-refusal");
    var idFile=new FileInfo(Path.Combine(scope,"descendant-id.txt"));
    Require(idFile.Exists&&idFile.Length>0&&idFile.Length<=10&&(idFile.Attributes&FileAttributes.ReparsePoint)==0,"invalid-descendant-receipt");
    uint descendant;string txt=File.ReadAllText(idFile.FullName);
    Require(uint.TryParse(txt,out descendant)&&descendant!=0&&descendant!=parent.Pid&&descendant.ToString(System.Globalization.CultureInfo.InvariantCulture)==txt,"invalid-descendant-id");
    uint[] members=Members(job);result.Active=checked((int)Active(job));result.Listed=members.Length;
    Require(result.Active==result.Listed&&members.Contains(parent.Pid)&&members.Contains(descendant),"incomplete-native-membership");
    var helperHashes=new List<string>();
    foreach(uint pid in members){
     IntPtr p=pid==parent.Pid?parent.Process:OpenProcess(QUERY_SYNC,false,pid);
     if(pid!=parent.Pid&&p!=IntPtr.Zero)held.Add(p);
     if(pid==parent.Pid||pid==descendant){
      bool exact=Expected(p,pid,earliest,job,hash);Require(exact,"fixture-identity-mismatch");result.ExpectedMembers++;
      if(pid==descendant){result.DescendantExact=true;descendantHandle=p;}
     }else{
      try{
       string image=Image(p,pid,earliest,job);
       // Never persist a PID, path, or unknown executable hash. Only the
       // exact system-console-host path may be classified and hashed.
       string console=Path.Combine(Environment.SystemDirectory,"conhost.exe");
       if(String.Equals(image,console,StringComparison.OrdinalIgnoreCase)&&(File.GetAttributes(console)&FileAttributes.ReparsePoint)==0){
        helperHashes.Add(Hash(console));result.ConsoleHelpers++;
       }else result.UnknownMembers++;
      }catch{result.UnknownMembers++;}
     }
    }
    result.HelperImageSha256=helperHashes.ToArray();
    result.StableMembership=Members(job).SequenceEqual(members)&&Active(job)==result.Active&&Live(parent.Process)&&held.All(Live);
    Require(result.StableMembership&&result.ExpectedMembers==2&&result.UnknownMembers==0,"unknown-or-changing-members");
    // Detached is the candidate strict positive control; do not accept any
    // extra members or relax the original expected count.
    if(mode=="detached")Require(result.Active==2&&result.ConsoleHelpers==0,"detached-exact-two-refusal");
   }catch(InvalidOperationException ex){result.Failure=ex.Message;}
   catch{result.Failure="unexpected-native-exception";}
   finally{
    try{
     if(assigned&&job!=IntPtr.Zero){result.StopIssued=TerminateJobObject(job,STOP_CODE);}
     else if(parent.Process!=IntPtr.Zero&&parent.Pid!=0&&GetProcessId(parent.Process)==parent.Pid){
      result.StopIssued=!Live(parent.Process)||TerminateProcess(parent.Process,STOP_CODE);
     }
     bool parentSignaled=parent.Process!=IntPtr.Zero&&WaitForSingleObject(parent.Process,5000)==WAIT_OBJECT_0;
     result.RetainedSignaledCount=held.Count(p=>WaitForSingleObject(p,1000)==WAIT_OBJECT_0);bool retained=result.RetainedSignaledCount==held.Count;
     var deadline=Stopwatch.StartNew();while(job!=IntPtr.Zero&&Active(job)!=0&&deadline.ElapsedMilliseconds<5000)Thread.Sleep(15);
     uint exit;bool exactExit=parentSignaled&&GetExitCodeProcess(parent.Process,out exit);
     if(parentSignaled&&GetExitCodeProcess(parent.Process,out exit))result.ParentExitCode=exit;
     if(descendantHandle!=IntPtr.Zero&&WaitForSingleObject(descendantHandle,0)==WAIT_OBJECT_0&&GetExitCodeProcess(descendantHandle,out exit))result.DescendantExitCode=exit;
     if(job!=IntPtr.Zero){result.FinalActive=Active(job);result.FinalListed=Members(job).Length;}
     result.CleanupProven=assigned&&result.StopIssued&&exactExit&&result.ParentExitCode==STOP_CODE&&result.DescendantExitCode==STOP_CODE&&retained&&held.Count==result.Listed-1&&result.FinalActive==0&&result.FinalListed==0;
    }catch{result.CleanupProven=false;}
    foreach(var h in held)CloseHandle(h);
    if(parent.Thread!=IntPtr.Zero)CloseHandle(parent.Thread);
    if(parent.Process!=IntPtr.Zero)CloseHandle(parent.Process);
    if(job!=IntPtr.Zero&&job!=new IntPtr(-1))CloseHandle(job);
   }
  }
  return result;
 }
 static int Main(string[] args) {
  try{
   Require(IntPtr.Size==8&&Marshal.SizeOf(typeof(ExtendedLimits))==144&&Marshal.SizeOf(typeof(Startup))==104&&Marshal.SizeOf(typeof(ProcessInfo))==24,"native-layout");
   OrdinaryDirectory(Root);Require(Path.GetFileName(Self)=="ConsoleJobDiagnostic.exe"&&(File.GetAttributes(Self)&FileAttributes.ReparsePoint)==0,"fixed-executable");
   if(args.Length==3&&(args[0]=="parent"||args[0]=="descendant"))return ChildRole(args[0],args[1],args[2]);
   Require(args.Length==1&&args[0]=="--fixed-diagnostic","fixed-entry-only");
   Require(Environment.GetEnvironmentVariable("GITHUB_ACTIONS")=="true","reviewed-hosted-only");
   string h=Hash(Self);
   var first=RunCase("no-window",h);
   var rows=new List<Observation>{first};
   // Unknown scope or cleanup holds the whole diagnostic, not just one case.
   if(first.Failure==null&&first.CleanupProven)rows.Add(RunCase("detached",h));
   bool valid=rows.Count==2&&rows.All(x=>x.Failure==null&&x.CleanupProven)&&rows[1].Active==2;
   string comparison=!valid?"hold":rows[0].ConsoleHelpers>0?"console-helper-difference-observed":"console-helper-difference-not-reproduced";
   var serializer=new JavaScriptSerializer();
   Console.WriteLine(serializer.Serialize(new {qualification="hosted-fixed-job-diagnostic-only",self_sha256=h,comparison,valid,cases=rows,native_client_qualified=false,external_supervisor_qualified=false,capture_qualified=false}));
   return valid?0:2;
  }catch{Console.WriteLine("{\"valid\":false,\"comparison\":\"entry-refused\"}");return 2;}
 }
}
