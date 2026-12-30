// SPDX-License-Identifier: MIT
// Source-only fixed non-media dual-custody fixture. No product, UI, audio, or capture.
using System.Diagnostics;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Text.Json;
using Microsoft.Win32.SafeHandles;
internal static class Program {
 // Deliberate execution hold. A separate reviewer must pin the complete build
 // and review the hosted-only runner before changing this marker.
 const bool SourceOnly=false;
 const uint QuerySync=0x101000,JobQueryTerminate=0x000C,StopCode=0x5151;
 const uint WaitObject=0,WaitTimeout=258;
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Startup {
  public int Size;public string? Reserved,Desktop,Title;public uint X,Y,XSize,YSize,XCount,YCount,Fill,Flags;
  public ushort Show,Reserved2Count;public IntPtr Reserved2,StdIn,StdOut,StdErr;
 }
 [StructLayout(LayoutKind.Sequential)] struct ProcInfo {public IntPtr Process,Thread;public uint Pid,Tid;}
 [StructLayout(LayoutKind.Sequential)] struct SecAttr {public uint Length;public IntPtr Descriptor;[MarshalAs(UnmanagedType.Bool)] public bool Inherit;}
 [StructLayout(LayoutKind.Sequential)] struct BasicProcess {public IntPtr Reserved1,Peb,Reserved2,Reserved3,UniquePid,ParentPid;}
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint GetProcessId(SafeProcessHandle p);
 [DllImport("kernel32.dll")] static extern IntPtr GetCurrentProcess();
 [DllImport("kernel32.dll",SetLastError=true)] static extern SafeProcessHandle OpenProcess(uint access,bool inherit,uint pid);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool DuplicateHandle(IntPtr sourceProcess,SafeHandle source,SafeProcessHandle targetProcess,out IntPtr target,uint access,bool inherit,uint options);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool IsProcessInJob(SafeProcessHandle p,SafeFileHandle j,out bool member);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool QueryInformationJobObject(SafeFileHandle job,int cls,[Out] byte[] b,uint size,out uint returned);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateJobObject(SafeFileHandle j,uint code);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(SafeProcessHandle p,uint ms);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetExitCodeProcess(SafeProcessHandle p,out uint code);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool ProcessIdToSessionId(uint pid,out uint session);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetNamedPipeClientProcessId(SafePipeHandle p,out uint pid);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetNamedPipeServerProcessId(SafePipeHandle p,out uint pid);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern SafePipeHandle CreateNamedPipeW(string name,uint openMode,uint pipeMode,uint maxInstances,uint outBytes,uint inBytes,uint defaultMs,ref SecAttr attr);
 [DllImport("advapi32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern bool ConvertStringSecurityDescriptorToSecurityDescriptorW(string sddl,uint revision,out IntPtr sd,out uint bytes);
 [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr p);
 [DllImport("advapi32.dll",SetLastError=true)] static extern bool OpenProcessToken(SafeProcessHandle p,uint access,out SafeAccessTokenHandle token);
 [DllImport("ntdll.dll")] static extern int NtQueryInformationProcess(IntPtr p,int infoClass,out BasicProcess basic,uint size,out uint returned);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern bool CreateProcessW(string app,StringBuilder cmd,IntPtr pa,IntPtr ta,bool inherit,uint flags,IntPtr env,string cwd,ref Startup start,out ProcInfo pi);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool CloseHandle(IntPtr h);
 static readonly string Self=Environment.ProcessPath??"";
 static readonly string Root=Path.GetDirectoryName(Self)??"";
 static string Sha="",Sid="";
 static int Bytes;
 static uint Session;
 sealed class KnownRefusal : InvalidOperationException {internal string Code{get;}internal KnownRefusal(string code):base("fixed-refusal"){Code=code;}}
 static string Stage="entry",RoleName="driver";static Scenario? CurrentCase;static Guid? CurrentNonce;
 static string? LastIdentity;static bool? LastAccountSession;
 static void Mark(string stage)=>Stage=stage; // all stage/reason values are fixed source literals, never exception messages
 static string SafeReason(Exception ex)=>ex switch {KnownRefusal e=>e.Code,ProtocolRejection e=>"protocol-"+e.Code,OperationCanceledException=>"canceled-unknown",UnauthorizedAccessException=>"access-refused",IOException=>"io-unknown",System.ComponentModel.Win32Exception=>"native-unknown",_=>"unexpected-exception"};
 static void Check(bool yes,string reason){if(!yes)throw new KnownRefusal(reason);}
 static int? BoundedNativeError(int error)=>error>=0&&error<=65535?error:null;
 static void FailureFile(string role,Scenario c,Guid n,string reason,bool? cleanup=null,int? nativeError=null,string? prior=null){
  // Diagnostic-only: write fixed known-scope raw evidence once. No exception text, PID, path, raw IPC or environment data.
  if(role is not ("supervisor" or "guard" or "candidate" or "other-member" or "foreign" or "idle"))return;
  try{using var f=new FileStream(Path.Combine(Scope(n),role+"-failure.json"),FileMode.CreateNew,FileAccess.Write,FileShare.Read);JsonSerializer.Serialize(f,new{failureSchema=1,scenario=c.ToString(),role,stage=Stage,reason,prior,cleanup,nativeError,lastIdentity=LastIdentity,lastAccountSession=LastAccountSession,qualified=false,syntheticOnly=true});f.Flush(true);}catch{} // keep first receipt; failure observation never changes native control result
 }
 static string NormalizeSha(string? sha){Check(sha!=null&&sha.Length==64&&sha.All(Uri.IsHexDigit),"sha-format");return sha!.ToLowerInvariant();}
 static string Hash(string path){using var f=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);return NormalizeSha(Convert.ToHexString(SHA256.HashData(f)));}
 static uint OwnPid=>checked((uint)Environment.ProcessId);
 static bool Live(SafeProcessHandle p)=>WaitForSingleObject(p,0)==WaitTimeout;
 static bool Signal(SafeProcessHandle p)=>WaitForSingleObject(p,0)==WaitObject;
 static bool ExitIs(SafeProcessHandle p,uint code)=>Signal(p)&&GetExitCodeProcess(p,out uint exit)&&exit==code;
 static bool Member(SafeProcessHandle p,SafeFileHandle j)=>IsProcessInJob(p,j,out bool member)&&member;
 static uint Active(SafeFileHandle j){byte[] b=new byte[48];Check(QueryInformationJobObject(j,1,b,48,out uint n)&&n==48,"active-unknown");return BitConverter.ToUInt32(b,40);}
 static uint[] List(SafeFileHandle j){
  byte[] b=new byte[8+8*4];Check(QueryInformationJobObject(j,3,b,(uint)b.Length,out uint n)&&n>=8&&n<=b.Length,"list-unknown");
  uint assigned=BitConverter.ToUInt32(b,0),listed=BitConverter.ToUInt32(b,4);
  Check(assigned==listed&&listed<=4&&n>=8+8*listed,"list-incomplete");
  var ids=new List<uint>();for(int i=0;i<listed;i++){ulong v=BitConverter.ToUInt64(b,8+8*i);Check(v>0&&v<=uint.MaxValue,"list-id");ids.Add((uint)v);}
  Check(ids.Distinct().Count()==ids.Count,"list-duplicate");return ids.Order().ToArray();
 }
 static bool Limits(SafeFileHandle j){byte[] b=new byte[144];return QueryInformationJobObject(j,9,b,144,out uint n)&&n==144&&BitConverter.ToUInt32(b,16)==0x2000;}
 static bool SameAccountSession(SafeProcessHandle h,uint pid){
  if(!ProcessIdToSessionId(pid,out uint session)||session!=Session||!OpenProcessToken(h,8,out var token))return false;
  using(token)using(var who=new WindowsIdentity(token.DangerousGetHandle()))return who.User?.Value==Sid;
 }
 static long Exact(SafeProcessHandle p,uint pid,long creation=0,long notBefore=0){
  var proof=ProcessIdentity.Read(p,pid,creation,notBefore,Self,Sha,Bytes);
  LastIdentity=proof.State.ToString();LastAccountSession=null;
  bool verified=proof.State==ProcessIdentity.Status.Verified;
  if(verified)LastAccountSession=SameAccountSession(p,pid);
  Check(verified&&LastAccountSession==true,"exact-peer-refused");
  return proof.CreationTicks;
 }
 static bool ExactOne(SafeFileHandle j,SafeProcessHandle p,uint pid,long creation){
  return Limits(j)&&Member(p,j)&&Active(j)==1&&List(j).SequenceEqual(new[]{pid})&&Exact(p,pid,creation)>0;
 }
 static SafeProcessHandle ExactSameImagePair(SafeFileHandle j,SafeProcessHandle root,uint pid,long creation){
  Check(Limits(j)&&Member(root,j)&&Exact(root,pid,creation)>0,"pair-root");
  var ids=List(j);Check(ids.Length==2&&ids.Contains(pid)&&Active(j)==2,"exact-two");
  uint other=ids.Single(x=>x!=pid);
  // The other live same-image member comes from the independently queried fresh owned job, never IPC/CLI. This does not prove a kernel direct-parent relation.
  var child=OpenProcess(QuerySync,false,other);
  try{
   Check(!child.IsInvalid&&Member(child,j)&&Exact(child,other,0,creation)>0,"descendant-identity");
   Check(List(j).SequenceEqual(ids)&&Active(j)==2&&Member(root,j)&&Member(child,j),"pair-changed");return child;
  }catch{child.Dispose();throw;}
 }
 static bool Cleanup(SafeFileHandle j,SafeProcessHandle p,SafeProcessHandle? descendant,bool stop){
  try{
   if(stop&&!TerminateJobObject(j,StopCode))return false;
   var watch=Stopwatch.StartNew();while(watch.ElapsedMilliseconds<5000){
    if(Signal(p)&&(descendant is null||Signal(descendant))&&Active(j)==0&&List(j).Length==0)
      return ExitIs(p,StopCode)&&(descendant is null||ExitIs(descendant,StopCode));
    Thread.Sleep(20);
   }
  }catch{}
  return false;
 }
 static void Ordinary(string p){for(DirectoryInfo? d=new(p);d!=null;d=d.Parent)Check(d.Exists&&(d.Attributes&FileAttributes.ReparsePoint)==0,"nonordinary-root");}
 static string Scope(Guid n){Check(n!=Guid.Empty,"nonce");string p=Path.Combine(Root,n.ToString("N"));Ordinary(p);return p;}
 static string Name(Guid n,string k)=>@"Local\DualCustodyFixed-"+n.ToString("N")+"-"+k;
 static string PipeName(Guid n)=>"DualCustodyFixed-"+n.ToString("N");
 static string ObserverPipeName(Guid n)=>"DualCustodyFixedObserver-"+n.ToString("N");
 static string[] Role(string role,Scenario c,Guid n)=>new[]{role,((int)c).ToString(),n.ToString("N")};
 static (SafeProcessHandle P,uint Pid) Launch(string role,Scenario c,Guid n){
  Check(role is "guard" or "descendant" or "idle" or "foreign","fixed-role");
  var start=new Startup{Size=Marshal.SizeOf<Startup>()};
  string cmd="\""+Self+"\" "+string.Join(" ",Role(role,c,n));
  Check(CreateProcessW(Self,new StringBuilder(cmd),IntPtr.Zero,IntPtr.Zero,false,8,IntPtr.Zero,Root,ref start,out var pi),"fixed-detached-launch");
  Check(pi.Process!=IntPtr.Zero&&pi.Thread!=IntPtr.Zero&&pi.Pid!=0,"launch-identity");
  CloseHandle(pi.Thread);return(new SafeProcessHandle(pi.Process,true),pi.Pid);
 }
 static NamedPipeServerStream Pipe(Guid n,bool observer=false) {
  // DACL grants only this account; native flags require local clients and a fresh single instance.
  Check(ConvertStringSecurityDescriptorToSecurityDescriptorW("D:P(A;;GA;;;"+Sid+")",1,out IntPtr sd,out _),"pipe-dacl");
  try {
   var attr=new SecAttr{Length=(uint)Marshal.SizeOf<SecAttr>(),Descriptor=sd,Inherit=false};
   var h=CreateNamedPipeW(@"\\.\pipe\"+(observer?ObserverPipeName(n):PipeName(n)),0x40080003,0x00000008,1,256,256,0,ref attr);
   if(h.IsInvalid){h.Dispose();throw new InvalidOperationException("fresh-local-pipe");}
   return new NamedPipeServerStream(PipeDirection.InOut,true,false,h);
  }finally{LocalFree(sd);}
 }
 static uint ParentPid(){
  Check(NtQueryInformationProcess(GetCurrentProcess(),0,out var b,(uint)Marshal.SizeOf<BasicProcess>(),out uint len)==0&&len==(uint)Marshal.SizeOf<BasicProcess>(),"own-parent-unavailable");
  long p=b.ParentPid.ToInt64();Check(p>0&&p<=uint.MaxValue,"own-parent-id");return (uint)p;
 }
 static void Send(PipeStream pipe,Frame f,int timeout=3000){
  using var c=new CancellationTokenSource(timeout);pipe.WriteAsync(f.Encode(),c.Token).AsTask().GetAwaiter().GetResult();pipe.FlushAsync(c.Token).GetAwaiter().GetResult();
 }
 static Frame Read(PipeStream pipe,Kind kind,Scenario c,Guid n,int timeout=3000){
  using var ct=new CancellationTokenSource(timeout);var b=new byte[Frame.Bytes];int offset=0;
  try{while(offset<b.Length){int got=pipe.ReadAsync(b.AsMemory(offset),ct.Token).AsTask().GetAwaiter().GetResult();if(got==0)throw new ProtocolRejection(offset==0?Rejection.PeerEof:Rejection.Malformed);offset+=got;}}
  catch(OperationCanceledException) when(ct.IsCancellationRequested){throw new ProtocolRejection(offset==0?Rejection.ReadTimeout:Rejection.Malformed);}
  // Other I/O/native exceptions remain unknown. Partial frame is not expected EOF/timeout.
  return Frame.Decode(b,kind,c,n);
 }
 static void WriteNew(Guid n,string leaf,object receipt){
  Check(leaf is "supervisor.json" or "guard.json","fixed-receipt");
  using var f=new FileStream(Path.Combine(Scope(n),leaf),FileMode.CreateNew,FileAccess.Write,FileShare.Read);
  JsonSerializer.Serialize(f,receipt);f.Flush(true);
 }
 static void WaitReady(Guid n){
  using var p=EventWaitHandle.OpenExisting(Name(n,"pair"));Check(p.WaitOne(4000),"pair-timeout");
 }
 static int Candidate(Scenario c,Guid n,bool descendant){
  Mark("candidate-scope");Scope(n);
  if(descendant){using var ready=EventWaitHandle.OpenExisting(Name(n,"desc-ready"));Check(ready.Set(),"desc-ready");Thread.Sleep(20000);return 91;}
  using var ran=EventWaitHandle.OpenExisting(Name(n,"ran"));Check(ran.Set(),"candidate-ran");
  Mark("candidate-launch-fixed-member");var child=Launch("descendant",c,n);
  using(child.P){_=Exact(child.P,child.Pid,0,DateTime.UtcNow.AddSeconds(-3).Ticks);
   using var d=EventWaitHandle.OpenExisting(Name(n,"desc-ready"));Check(d.WaitOne(3000),"descendant-timeout");
   using var pair=EventWaitHandle.OpenExisting(Name(n,"pair"));Check(pair.Set(),"pair-ready");Thread.Sleep(20000);return 91;}
 }
 static string VerifyGuardRefusal(Guid n,Scenario c){
  var f=new FileInfo(Path.Combine(Scope(n),"guard.json"));Check(f.Exists&&f.Length>0&&f.Length<=4096&&(f.Attributes&FileAttributes.ReparsePoint)==0,"negative-guard-receipt");
  using var doc=JsonDocument.Parse(File.ReadAllBytes(f.FullName));var r=doc.RootElement;
  Check(r.GetProperty("scenario").GetString()==c.ToString()&&r.GetProperty("qualified").GetBoolean()&&r.GetProperty("syntheticOnly").GetBoolean()&&RefusalPolicy.MatchesGuard(c,r.GetProperty("observedRefusal").GetString()??"")&&r.GetProperty("actualCustody").GetBoolean()&&r.GetProperty("candidateSignaled").GetBoolean()&&r.GetProperty("active").GetInt32()==0&&r.GetProperty("listed").GetInt32()==0&&r.GetProperty("noStart").GetBoolean(),"negative-guard-receipt-fields");
  return Hash(f.FullName);
 }
 static int Guard(Scenario c,Guid n){
  Mark("guard-connect");Scope(n);using var pipe=new NamedPipeClientStream(".",PipeName(n),PipeDirection.InOut,PipeOptions.Asynchronous);
  using(var ct=new CancellationTokenSource(3000))pipe.ConnectAsync(ct.Token).GetAwaiter().GetResult();
  // No arbitrary PID. Only server matching this process's kernel-reported direct parent.
  Mark("guard-parent-identity");uint parent=ParentPid();Check(GetNamedPipeServerProcessId(pipe.SafePipeHandle,out uint server)&&server==parent,"server-parent-mismatch");
  using var supervisor=OpenProcess(QuerySync,false,parent);Check(!supervisor.IsInvalid,"server-query");
  long serverCreated=Exact(supervisor,parent),ownCreated=Process.GetCurrentProcess().StartTime.ToUniversalTime().Ticks;
  Check(serverCreated<=ownCreated,"server-reused");Send(pipe,new(Kind.Hello,c,n));
  Mark("guard-read-offer");Frame offer=Read(pipe,Kind.Offer,c,n);
  // Values arrive only through the authenticated one-use peer, never from command-line.
  using var job=new SafeFileHandle(new IntPtr(offer.Job),true);using var candidate=new SafeProcessHandle(new IntPtr(offer.Child),true);
  bool custody=false,clean=false;SafeProcessHandle? desc=null;
  try{
   Mark("guard-custody");long actualCreation=Exact(candidate,offer.Pid); // all PID, live, path, SHA, creation, account and session checks must first pass
   custody=ExactOne(job,candidate,offer.Pid,actualCreation);
   Check(custody&&Live(supervisor)&&GetNamedPipeServerProcessId(pipe.SafePipeHandle,out uint again)&&again==parent,"guard-custody");
   if(c is Scenario.BadOffer or Scenario.MissingAck or Scenario.WrongAck or Scenario.Replay){
    Mark("guard-negative-control");string observed;
    if(c==Scenario.BadOffer){
     Check(offer.Creation==checked(actualCreation+1),"bad-offer-not-exact-delta");
     var wrong=ProcessIdentity.Read(candidate,offer.Pid,offer.Creation,0,Self,Sha,Bytes);
     Check(wrong.State==ProcessIdentity.Status.TimeMismatch&&wrong.CreationTicks==actualCreation&&wrong.Pid==offer.Pid&&wrong.Error==0&&ExactOne(job,candidate,offer.Pid,actualCreation),"bad-offer-not-exact-time-mismatch");
     observed="exact-time-mismatch";pipe.Dispose(); // deliberate exact zero-byte EOF, before any ACK
    }else{
     Check(offer.Creation==actualCreation&&ExactOne(job,candidate,offer.Pid,offer.Creation),"negative-offer-not-exact");
     if(c==Scenario.MissingAck){observed="withheld-ack";Thread.Sleep(4500);}
     else if(c==Scenario.WrongAck){observed="sent-wrong-nonce";Guid wrong;do{wrong=Guid.NewGuid();}while(wrong==n);Send(pipe,new(Kind.Ack,c,wrong));}
     else{observed="replayed-hello";Send(pipe,new(Kind.Hello,c,n));}
    }
    clean=Cleanup(job,candidate,null,false);using var started=EventWaitHandle.OpenExisting(Name(n,"ran"));bool noStart=!started.WaitOne(0);
    Check(clean&&noStart&&RefusalPolicy.MatchesGuard(c,observed),"negative-guard-cleanup");
    WriteNew(n,"guard.json",new{scenario=c.ToString(),qualified=true,observedRefusal=observed,actualCustody=custody,candidateSignaled=Signal(candidate),active=Active(job),listed=List(job).Length,noStart,syntheticOnly=true});return 79;
   }
   Check(offer.Creation==actualCreation&&ExactOne(job,candidate,offer.Pid,offer.Creation),"positive-offer-not-exact");
   Mark("guard-ack");Send(pipe,new(Kind.Ack,c,n));_=Read(pipe,Kind.Running,c,n);
   Mark("guard-pair");WaitReady(n);desc=ExactSameImagePair(job,candidate,offer.Pid,offer.Creation);Send(pipe,new(Kind.Pair,c,n));
   if(c==Scenario.GuardLoss){Environment.Exit(77);return 77;}
   if(c==Scenario.SupervisorLoss){
    Mark("guard-supervisor-loss");Check(WaitForSingleObject(supervisor,5000)==WaitObject&&ExitIs(supervisor,78),"supervisor-loss-not-proven");
    Check(Live(candidate)&&Live(desc)&&Active(job)==2&&List(job).Length==2,"pair-not-live-after-supervisor-loss");
    clean=Cleanup(job,candidate,desc,true);
    WriteNew(n,"guard.json",new{scenario=c.ToString(),qualified=false,cleanupObserved=clean,scope="cleanup-only-guard-exit-unverified",peerSignaled=true,stopBy="guard",beforeStopLivePair=true,candidateSignaled=Signal(candidate),otherOwnedMemberSignaled=Signal(desc),active=Active(job),listed=List(job).Length,syntheticOnly=true});
    return clean?0:92;
   }
   Mark("guard-stop-proof");_=Read(pipe,Kind.Stop,c,n,6000);clean=Cleanup(job,candidate,desc,false);Check(clean,"guard-poststop");
   WriteNew(n,"guard.json",new{scenario=c.ToString(),qualified=clean,peerSignaled=false,stopBy="supervisor",candidateSignaled=Signal(candidate),otherOwnedMemberSignaled=Signal(desc),active=Active(job),listed=List(job).Length,syntheticOnly=true});
   Send(pipe,new(Kind.Done,c,n));return 0;
  }catch(Exception ex){
   if(custody)clean=Cleanup(job,candidate,desc,true);
   FailureFile("guard",c,n,SafeReason(ex),custody?clean:null);
   return 92; // sticky refusal, even when cleanup passes
  }finally{desc?.Dispose();}
 }
 static int ForeignPeerControl(Guid n){
  Mark("foreign-expected-peer-control");Scope(n);using var pipe=Pipe(n);
  var intended=Launch("idle",Scenario.ForeignPeer,n);using var intendedHandle=intended.P;long expected=Exact(intendedHandle,intended.Pid);
  var foreign=Launch("foreign",Scenario.ForeignPeer,n);using var foreignHandle=foreign.P;long actual=Exact(foreignHandle,foreign.Pid);
  using(var ct=new CancellationTokenSource(3000))pipe.WaitForConnectionAsync(ct.Token).GetAwaiter().GetResult();
  bool refused=GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint connected)&&connected==foreign.Pid&&connected!=intended.Pid&&Exact(foreignHandle,connected,actual)>0&&Exact(intendedHandle,intended.Pid,expected)>0;
  // Refuse before any offer, candidate job, duplicate or resume. Close only own pipe.
  pipe.Dispose();bool peersExited=WaitForSingleObject(foreignHandle,5000)==WaitObject&&ExitIs(foreignHandle,79)&&WaitForSingleObject(intendedHandle,5000)==WaitObject&&ExitIs(intendedHandle,79);
  WriteNew(n,"supervisor.json",new{scenario=Scenario.ForeignPeer.ToString(),qualified=refused&&peersExited,foreignPeerRefused=refused,peerCleanup=peersExited,candidateCreated=false,candidateResumed=false,syntheticOnly=true});return refused&&peersExited?0:92;
 }
 static int Foreign(Guid n){
  Mark("foreign-connect");Scope(n);using var pipe=new NamedPipeClientStream(".",PipeName(n),PipeDirection.InOut,PipeOptions.Asynchronous);
  using(var ct=new CancellationTokenSource(3000))pipe.ConnectAsync(ct.Token).GetAwaiter().GetResult();
  Check(GetNamedPipeServerProcessId(pipe.SafePipeHandle,out uint server)&&server==ParentPid(),"foreign-parent");
  try{_=Read(pipe,Kind.Offer,Scenario.ForeignPeer,n);return 92;}catch(ProtocolRejection ex) when(ex.Code==Rejection.PeerEof){return 79;}
 }
 static void AnnounceGuardToDriver(Scenario c,Guid n,SafeProcessHandle guard,uint guardPid,long guardCreation){
  Check(c==Scenario.SupervisorLoss,"observer-case");Mark("supervisor-observer-connect");
  using var pipe=new NamedPipeClientStream(".",ObserverPipeName(n),PipeDirection.InOut,PipeOptions.Asynchronous);
  using(var ct=new CancellationTokenSource(3000))pipe.ConnectAsync(ct.Token).GetAwaiter().GetResult();
  // Exact kernel parent, not a caller-selected PID or a general duplication destination.
  uint parent=ParentPid();Check(GetNamedPipeServerProcessId(pipe.SafePipeHandle,out uint server)&&server==parent,"observer-parent-mismatch");
  using var driver=OpenProcess(QuerySync,false,parent);Check(!driver.IsInvalid,"observer-parent-query");
  long driverCreation=Exact(driver,parent);using var self=Process.GetCurrentProcess();Check(driverCreation<=self.StartTime.ToUniversalTime().Ticks,"observer-parent-reused");
  Check(Exact(guard,guardPid,guardCreation)>0,"observer-original-guard");
  // Offer has identity metadata only. No job or process handle is transmitted or duplicated.
  Mark("supervisor-observer-offer");Send(pipe,new(Kind.ObserverOffer,c,n,0,0,guardPid,guardCreation));
  _=Read(pipe,Kind.ObserverAck,c,n);
  Mark("supervisor-observer-recheck");Check(Live(driver)&&GetNamedPipeServerProcessId(pipe.SafePipeHandle,out uint again)&&again==parent&&Exact(driver,again,driverCreation)>0&&Exact(guard,guardPid,guardCreation)>0,"observer-parent-or-guard-lost");
 }
 static SafeProcessHandle BindGuardObserver(NamedPipeServerStream pipe,Scenario c,Guid n,SafeFileHandle outerJob,SafeProcessHandle supervisor,uint supervisorPid,long supervisorCreation){
  Check(c==Scenario.SupervisorLoss,"observer-case");Mark("driver-observer-peer");
  using(var ct=new CancellationTokenSource(3000))pipe.WaitForConnectionAsync(ct.Token).GetAwaiter().GetResult();
  Check(GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint peer)&&peer==supervisorPid&&Exact(supervisor,peer,supervisorCreation)>0&&Member(supervisor,outerJob),"observer-client-identity");
  Frame offered=Read(pipe,Kind.ObserverOffer,c,n);
  // D discovers F solely from its fresh anonymous outer job list, not a caller PID.
  Mark("driver-observer-bind");var ids=List(outerJob);Check(Limits(outerJob)&&Active(outerJob)==2&&ids.Length==2&&ids.Contains(supervisorPid),"observer-exact-outer-pair");
  uint discovered=ids.Single(x=>x!=supervisorPid);Check(discovered==offered.Pid&&offered.Creation>=supervisorCreation,"observer-offer-identity");
  var guard=OpenProcess(QuerySync,false,discovered); // only QUERY_LIMITED_INFORMATION|SYNCHRONIZE; no terminate or duplicate authority
  try{
   Check(!guard.IsInvalid&&Member(guard,outerJob)&&Exact(guard,discovered,offered.Creation,supervisorCreation)>0,"observer-guard-identity");
   Check(Limits(outerJob)&&Active(outerJob)==2&&List(outerJob).SequenceEqual(ids)&&Member(supervisor,outerJob)&&Member(guard,outerJob)&&Live(guard)&&GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint again)&&again==supervisorPid&&Exact(supervisor,again,supervisorCreation)>0,"observer-final-recheck");
   Mark("driver-observer-ack");Send(pipe,new(Kind.ObserverAck,c,n));return guard;
  }catch{guard.Dispose();throw;}
 }
 static int Supervisor(Scenario c,Guid n){
  Mark("supervisor-setup");if(c==Scenario.ForeignPeer)return ForeignPeerControl(n);
  Scope(n);using var pipe=Pipe(n);
  using var ran=new EventWaitHandle(false,EventResetMode.ManualReset,Name(n,"ran"),out bool a);
  using var dr=new EventWaitHandle(false,EventResetMode.ManualReset,Name(n,"desc-ready"),out bool b);
  using var pair=new EventWaitHandle(false,EventResetMode.ManualReset,Name(n,"pair"),out bool d);Check(a&&b&&d,"event-collision");
  Mark("supervisor-guard-launch");var guard=Launch("guard",c,n);using var guardHandle=guard.P;long guardCreated=Exact(guardHandle,guard.Pid);
  using(var ct=new CancellationTokenSource(3000))pipe.WaitForConnectionAsync(ct.Token).GetAwaiter().GetResult();
  Mark("supervisor-peer-identity");Check(GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint peer)&&peer==guard.Pid&&Exact(guardHandle,peer,guardCreated)>0,"client-identity");_=Read(pipe,Kind.Hello,c,n);
  // Before even constructing the candidate job, the fixed SupervisorLoss case requires D's exact independent guard binding ACK. Existing F ACK remains required for candidate resume.
  if(c==Scenario.SupervisorLoss)AnnounceGuardToDriver(c,n,guardHandle,guard.Pid,guardCreated);
  var gate=new ProtocolGate();var owned=new OwnedCaptureJob();bool resumed=false,stop=false,clean=false,exactBefore=false,peerLost=false,beforeStopLivePair=false,candidateSignaled=false,otherOwnedMemberSignaled=false,ranBeforeAck=false;uint? finalActive=null;int? finalListed=null;bool negativeDirectStopAttempted=false;int? negativeDirectStopError=null;bool? negativeClosureObserved=null;
  SafeFileHandle? observedJob=null;SafeProcessHandle? root=null,desc=null;uint pid=0;long created=0;
  bool negative=c is Scenario.BadOffer or Scenario.MissingAck or Scenario.Replay or Scenario.WrongAck;
  string reason="not-run";Rejection ackRejection=Rejection.Unknown;string? guardRefusalSha=null;
  try {
   bool Approve(SafeFileHandle j,SafeProcessHandle p,uint id){
    try{Mark("supervisor-suspended-proof");observedJob=j;root=p;pid=id;created=Exact(p,id);exactBefore=ExactOne(j,p,id,created)&&!ran.WaitOne(0);
    Check(exactBefore,"before-resume");
    // Only returned guard process handle is a duplication destination. No same-access or inherit.
    Mark("supervisor-duplicate-handles");Check(DuplicateHandle(GetCurrentProcess(),j,guardHandle,out IntPtr jd,JobQueryTerminate,false,0),"duplicate-job");
    Check(DuplicateHandle(GetCurrentProcess(),p,guardHandle,out IntPtr pd,QuerySync,false,0),"duplicate-child");
    Mark("supervisor-offer");Send(pipe,new(Kind.Offer,c,n,jd.ToInt64(),pd.ToInt64(),id,c==Scenario.BadOffer?created+1:created));
    Mark("supervisor-read-ack");try{_=Read(pipe,Kind.Ack,c,n);}catch(ProtocolRejection ex){gate.Refuse();ackRejection=ex.Code;reason=RefusalPolicy.MatchesAck(c,ex.Code)?"expected-ack-refusal":"unexpected-ack-refusal";return false;}catch{gate.Refuse();reason="unknown-ack-io-or-native";return false;}
    // An ACK in any negative case is itself unexpected; do not resume.
    if(negative){gate.Refuse();reason="unexpected-affirmative-ack";return false;}
    Mark("supervisor-recheck-ack");bool stillExact=ExactOne(j,p,id,created)&&!ran.WaitOne(0)&&GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint again)&&again==guard.Pid&&Exact(guardHandle,again,guardCreated)>0;
    return gate.Ack(true,true,stillExact,true)&&gate.Resume(stillExact);
    }catch(Exception ex){gate.Refuse();reason=SafeReason(ex);throw;} // existing OwnedCaptureJob catches callback failure; preserve fixed reason only
   }
   Mark("supervisor-atomic-launch");resumed=owned.Start(Self,Role("candidate",c,n),Sha,Bytes,DateTime.UtcNow.Ticks,Approve);
   if(negative){
    Mark("supervisor-negative-proof");Check(!resumed&&gate.Failed&&exactBefore&&!ran.WaitOne(0)&&observedJob!=null&&root!=null&&reason=="expected-ack-refusal"&&RefusalPolicy.MatchesAck(c,ackRejection),"negative-admission");
    // Exact negative admission already refused before any resume. Rebind the original retained assigned handles and no-start evidence immediately before direct stop.
    Mark("supervisor-negative-direct-stop");Check(owned.Assigned&&!owned.Started&&owned.Pid==pid&&ReferenceEquals(owned.Child,root)&&ExactOne(observedJob!,root!,pid,created)&&!ran.WaitOne(0),"negative-exact-stop-binding");
    negativeDirectStopAttempted=true;
    stop=TerminateJobObject(observedJob!,StopCode);int directError=stop?0:Marshal.GetLastWin32Error(); // capture immediately; no redundant child termination in this qualified path
    negativeDirectStopError=BoundedNativeError(directError);
    // Observe actual signal/exit/empty even if direct API failed; this does not turn a false call into a pass.
    negativeClosureObserved=Cleanup(observedJob!,root!,null,false)&&!ran.WaitOne(0);
    clean=stop&&negativeClosureObserved==true;
    Check(WaitForSingleObject(guardHandle,8000)==WaitObject&&ExitIs(guardHandle,79),"negative-guard-result");guardRefusalSha=VerifyGuardRefusal(n,c);
    reason=clean?"expected-refusal":"negative-cleanup";
   } else {
    Mark("supervisor-resume-proof");Check(resumed&&gate.Resumed&&observedJob!=null&&root!=null,"resume-refusal");
    // Precheck+ResumeThread cannot be atomic with the other process's survival.
    // Recheck the actual live peer immediately; failure goes to exact owned-job stop.
    Check(Live(guardHandle)&&GetNamedPipeClientProcessId(pipe.SafePipeHandle,out uint postPeer)&&postPeer==guard.Pid&&Exact(guardHandle,postPeer,guardCreated)>0,"post-resume-peer-loss");Send(pipe,new(Kind.Running,c,n));
    Mark("supervisor-pair");Check(pair.WaitOne(4000),"pair-timeout");desc=ExactSameImagePair(observedJob!,root!,pid,created);_=Read(pipe,Kind.Pair,c,n);
    if(c==Scenario.SupervisorLoss){Environment.Exit(78);return 78;}
    if(c==Scenario.GuardLoss){peerLost=WaitForSingleObject(guardHandle,5000)==WaitObject&&ExitIs(guardHandle,77);Check(peerLost,"guard-loss-not-proven");}
    Mark("supervisor-stop-proof");beforeStopLivePair=Live(root!)&&Live(desc)&&Member(root!,observedJob!)&&Member(desc,observedJob!)&&Active(observedJob!)==2&&List(observedJob!).Length==2;Check(beforeStopLivePair,"pair-not-live-before-stop");
    stop=TerminateJobObject(observedJob!,StopCode);clean=stop&&Cleanup(observedJob!,root!,desc,false);
    if(c==Scenario.Normal){Send(pipe,new(Kind.Stop,c,n));_=Read(pipe,Kind.Done,c,n,6000);Check(WaitForSingleObject(guardHandle,3000)==WaitObject&&ExitIs(guardHandle,0),"guard-terminal");}
    Check(gate.IsSuccess(clean,Active(observedJob!)==0,List(observedJob!).Length==0,true),"cleanup-or-state");reason="expected-control";
   }
  }catch(Exception ex){gate.Refuse();string prior=reason;reason="sticky-failure";bool? closure=null;try{_=owned.Stop();if(observedJob!=null&&root!=null)closure=Cleanup(observedJob,root,desc,false);}catch{}FailureFile("supervisor",c,n,SafeReason(ex),closure,BoundedNativeError(owned.Error),prior);clean=false;}
  finally{
   try{if(observedJob!=null&&root!=null){candidateSignaled=Signal(root);otherOwnedMemberSignaled=desc!=null&&Signal(desc);finalActive=Active(observedJob);finalListed=List(observedJob).Length;}ranBeforeAck=!resumed&&ran.WaitOne(0);}catch{clean=false;}
   if(owned.Empty())owned.Dispose();desc?.Dispose();
  }
  bool passed=clean&&candidateSignaled&&finalActive==0&&finalListed==0&&(negative?reason=="expected-refusal"&&!resumed&&!ranBeforeAck:reason=="expected-control"&&resumed&&otherOwnedMemberSignaled&&beforeStopLivePair);
  WriteNew(n,"supervisor.json",new{scenario=c.ToString(),qualified=passed,exactBefore,resumed,stop,peerLost,cleanup=clean,reason,ackRejection=ackRejection.ToString(),guardRefusalSha,negativeDirectStopAttempted,negativeDirectStopError,negativeClosureObserved,beforeStopLivePair,candidateSignaled,otherOwnedMemberSignaled,ranBeforeAck,active=finalActive,listed=finalListed,syntheticOnly=true});
  return passed?0:92;
 }
 static int Driver(){
  Mark("driver-case-entry");int passed=0,partial=0;var receipts=new List<object>();
  foreach(Scenario c in Enum.GetValues<Scenario>()){
   CurrentCase=c;Mark("driver-case-scope");Guid n=Guid.NewGuid();string scope=Path.Combine(Root,n.ToString("N"));Check(!Directory.Exists(scope)&&!File.Exists(scope),"scope-collision");Directory.CreateDirectory(scope);Scope(n);
   using var observer=c==Scenario.SupervisorLoss?Pipe(n,true):null;
   var outer=new OwnedCaptureJob();SafeFileHandle? j=null;SafeProcessHandle? s=null,retainedGuard=null;bool launched=false,observerBound=false;uint pid=0;long supervisorCreation=0;
   try{
    Mark("driver-outer-launch");launched=outer.Start(Self,Role("supervisor",c,n),Sha,Bytes,DateTime.UtcNow.Ticks,(job,p,id)=>{j=job;s=p;pid=id;supervisorCreation=Exact(p,id);return ExactOne(job,p,id,supervisorCreation);});
    Check(launched&&s!=null&&j!=null,"outer-launch");
    Mark("driver-outer-watch");var watch=Stopwatch.StartNew();
    if(c==Scenario.SupervisorLoss){Check(observer!=null,"observer-server-required");retainedGuard=BindGuardObserver(observer!,c,n,j!,s!,pid,supervisorCreation);observerBound=true; /* keep D server handle open through S final authenticated recheck */}
    Mark("driver-outer-watch");while(watch.ElapsedMilliseconds<35000&&!(Signal(s!)&&Active(j!)==0&&List(j!).Length==0))Thread.Sleep(25);
    Check(outer.Empty()&&Signal(s!)&&Active(j!)==0&&List(j!).Length==0,"outer-deadline");
    Check(ExitIs(s!,c==Scenario.SupervisorLoss?78U:0U),"outer-supervisor-exit");
    Mark("driver-receipt");string leaf=c==Scenario.SupervisorLoss?"guard.json":"supervisor.json";var f=new FileInfo(Path.Combine(scope,leaf));
    Check(f.Exists&&f.Length>0&&f.Length<=4096&&(f.Attributes&FileAttributes.ReparsePoint)==0,"fixed-receipt");
    using var doc=JsonDocument.Parse(File.ReadAllBytes(f.FullName));var r=doc.RootElement;
    Check(r.GetProperty("scenario").GetString()==c.ToString()&&r.GetProperty("syntheticOnly").GetBoolean(),"receipt-refused");
    if(c==Scenario.SupervisorLoss){
     Check(!r.GetProperty("qualified").GetBoolean()&&r.GetProperty("cleanupObserved").GetBoolean()&&r.GetProperty("scope").GetString()=="cleanup-only-guard-exit-unverified"&&r.GetProperty("peerSignaled").GetBoolean()&&r.GetProperty("beforeStopLivePair").GetBoolean()&&r.GetProperty("candidateSignaled").GetBoolean()&&r.GetProperty("otherOwnedMemberSignaled").GetBoolean()&&r.GetProperty("active").GetInt32()==0&&r.GetProperty("listed").GetInt32()==0&&r.GetProperty("stopBy").GetString()=="guard","partial-loss-receipt");
     // Guard's own receipt remains cleanup-only; D now independently retains the exact original F query/sync handle before candidate creation.
     // S exact exit78 and outer signal/zero were checked above. No individual guard termination, only exact retained exit proof.
     Mark("driver-observer-final-exit");Check(observerBound&&retainedGuard!=null&&Signal(retainedGuard)&&ExitIs(retainedGuard,0),"observer-guard-exit-unverified");
     receipts.Add(new{scenario=c.ToString(),receiptSha=Hash(f.FullName),outerSignal=true,outerActive=0,outerListed=0,qualified=true,observerGuardBound=true,guardSignal=true,guardExitCode=0,guardCleanupReceiptQualified=false});passed++;outer.Dispose();continue;
    }
    Check(r.GetProperty("qualified").GetBoolean(),"receipt-not-qualified");
    if(c==Scenario.ForeignPeer){Check(r.GetProperty("foreignPeerRefused").GetBoolean()&&r.GetProperty("peerCleanup").GetBoolean()&&!r.GetProperty("candidateCreated").GetBoolean()&&!r.GetProperty("candidateResumed").GetBoolean(),"foreign-receipt");receipts.Add(new{scenario=c.ToString(),receiptSha=Hash(f.FullName),outerSignal=true,outerActive=0,outerListed=0,qualified=true});passed++;outer.Dispose();continue;}
    Check(r.GetProperty("candidateSignaled").GetBoolean()&&r.GetProperty("active").GetInt32()==0&&r.GetProperty("listed").GetInt32()==0,"receipt-cleanup");
    bool negative=c is Scenario.BadOffer or Scenario.MissingAck or Scenario.WrongAck or Scenario.Replay;
    Check(r.GetProperty("exactBefore").GetBoolean()&&r.GetProperty("stop").GetBoolean()&&r.GetProperty("cleanup").GetBoolean()&&r.GetProperty("resumed").GetBoolean()==!negative,"supervisor-receipt");
    if(negative){Check(!r.GetProperty("ranBeforeAck").GetBoolean()&&r.GetProperty("reason").GetString()=="expected-refusal"&&r.GetProperty("negativeDirectStopAttempted").GetBoolean()&&r.GetProperty("negativeDirectStopError").GetInt32()==0&&r.GetProperty("negativeClosureObserved").GetBoolean()&&Enum.TryParse<Rejection>(r.GetProperty("ackRejection").GetString(),out var observed)&&RefusalPolicy.MatchesAck(c,observed),"refusal-receipt");}
    else Check(r.GetProperty("otherOwnedMemberSignaled").GetBoolean()&&r.GetProperty("beforeStopLivePair").GetBoolean()&&r.GetProperty("peerLost").GetBoolean()==(c==Scenario.GuardLoss),"positive-receipt");
    string? guardSha=null;
    if(negative){guardSha=VerifyGuardRefusal(n,c);Check(guardSha==NormalizeSha(r.GetProperty("guardRefusalSha").GetString()),"guard-refusal-hash");}
    if(c==Scenario.Normal){var gf=new FileInfo(Path.Combine(scope,"guard.json"));Check(gf.Exists&&gf.Length>0&&gf.Length<=4096&&(gf.Attributes&FileAttributes.ReparsePoint)==0,"second-receipt");using var gd=JsonDocument.Parse(File.ReadAllBytes(gf.FullName));var gr=gd.RootElement;Check(gr.GetProperty("scenario").GetString()==c.ToString()&&gr.GetProperty("qualified").GetBoolean()&&gr.GetProperty("candidateSignaled").GetBoolean()&&gr.GetProperty("otherOwnedMemberSignaled").GetBoolean()&&gr.GetProperty("active").GetInt32()==0&&gr.GetProperty("listed").GetInt32()==0&&gr.GetProperty("stopBy").GetString()=="supervisor","second-receipt-proof");guardSha=Hash(gf.FullName);}
    receipts.Add(new{scenario=c.ToString(),receiptSha=Hash(f.FullName),guardSha,outerSignal=true,outerActive=0,outerListed=0,qualified=true});passed++;
   }catch(Exception ex){
    // Outer watchdog may stop its own fixed SYNTHETIC test tree only. Never a product/cover.
    string failureStage=Stage,reason=SafeReason(ex);bool? stopIssued=null,outerClosure=null,outerSignal=null,guardSignalAfterEmergencyCleanup=null;uint? outerActive=null,supervisorExitAfterEmergencyCleanup=null,guardExitAfterEmergencyCleanup=null;int? outerListed=null;
    try{stopIssued=outer.Stop();var w=Stopwatch.StartNew();while(!outer.Empty()&&w.ElapsedMilliseconds<5000)Thread.Sleep(20);outerClosure=outer.Empty();}catch{}
    // Supplemental queries cannot prevent the original already-proven cleanup/disposal.
    try{if(s!=null){outerSignal=Signal(s);if(outerSignal==true&&GetExitCodeProcess(s,out uint code)&&code<=65535)supervisorExitAfterEmergencyCleanup=code;}if(j!=null){outerActive=Active(j);outerListed=List(j).Length;}if(retainedGuard!=null){guardSignalAfterEmergencyCleanup=Signal(retainedGuard);if(guardSignalAfterEmergencyCleanup==true&&GetExitCodeProcess(retainedGuard,out uint guardCode)&&guardCode<=65535)guardExitAfterEmergencyCleanup=guardCode;}}catch{} // observation unavailable remains null
    if(outerClosure==true)try{outer.Dispose();}catch{}
    Console.WriteLine(JsonSerializer.Serialize(new{failureSchema=1,kind="driver-failure",scenario=c.ToString(),role="driver",stage=failureStage,reason,completedControls=passed,partial,outerLaunched=launched,stopIssued,outerClosure,outerSignal,outerActive,outerListed,supervisorExitAfterEmergencyCleanup,observerBound,guardSignalAfterEmergencyCleanup,guardExitAfterEmergencyCleanup,nativeError=BoundedNativeError(outer.Error),lastIdentity=LastIdentity,lastAccountSession=LastAccountSession,qualified=false,syntheticOnly=true}));
    return 2; // no retry or promotion
   }finally{retainedGuard?.Dispose();}
   if(outer.Empty())outer.Dispose();else return 2;
  }
  Console.WriteLine(JsonSerializer.Serialize(new{qualification="fixed-dual-custody-only",passed,partial,expected=Enum.GetValues<Scenario>().Length,selfSha=Sha,receipts,overallQualified=false,nativeClientQualified=false,guiCoverQualified=false,captureQualified=false}));return 2; // Even eight fixed hosted synthetic controls do not qualify a product, desktop or capture
 }
 static int Idle(Guid n){Scope(n);Thread.Sleep(4500);return 79;}
 static void PayloadPin(){
  string manifest=Path.Combine(Root,"payload-manifest.json");var f=new FileInfo(manifest);
  Check(f.Exists&&f.Length>0&&f.Length<=16384&&(f.Attributes&FileAttributes.ReparsePoint)==0&&Hash(manifest)==NormalizeSha(Environment.GetEnvironmentVariable("DUAL_CUSTODY_REVIEWED_MANIFEST_SHA256")),"payload-manifest-pin");
  string[] expected={"DualCustody.exe","DualCustody.dll","DualCustody.deps.json","DualCustody.runtimeconfig.json","DualCustody.pdb"};
  using var doc=JsonDocument.Parse(File.ReadAllBytes(manifest));var rows=doc.RootElement;Check(rows.ValueKind==JsonValueKind.Array&&rows.GetArrayLength()==expected.Length,"payload-roster");
  var seen=new HashSet<string>(StringComparer.Ordinal);
  foreach(var row in rows.EnumerateArray()){
   string leaf=row.GetProperty("name").GetString()??"";Check(expected.Contains(leaf,StringComparer.Ordinal)&&seen.Add(leaf),"payload-name");
   var item=new FileInfo(Path.Combine(Root,leaf));long length=row.GetProperty("size").GetInt64();string hash=row.GetProperty("sha256").GetString()??"";
   Check(item.Exists&&length>0&&length<=10*1024*1024&&item.Length==length&&(item.Attributes&FileAttributes.ReparsePoint)==0&&Hash(item.FullName)==NormalizeSha(hash),"payload-file");
  }
 }
 static int Main(string[] args){
  if(SourceOnly){Console.WriteLine("{\"failureSchema\":1,\"kind\":\"driver-failure\",\"role\":\"driver\",\"stage\":\"entry\",\"reason\":\"source-only-refusal\",\"caseReceiptScopeKnown\":false,\"qualified\":false,\"syntheticOnly\":true}");return 125;}
  try{
   Mark("entry-host-admission");Check(Environment.GetEnvironmentVariable("GITHUB_ACTIONS")=="true"&&OperatingSystem.IsWindows()&&IntPtr.Size==8,"reviewed-hosted-only");
   Mark("entry-source-payload");OwnedCaptureJob.ValidateX64Layout();Ordinary(Root);Check(Path.GetFileName(Self)=="DualCustody.exe"&&(File.GetAttributes(Self)&FileAttributes.ReparsePoint)==0,"fixed-apphost");
   using var held=new FileStream(Self,FileMode.Open,FileAccess.Read,FileShare.Read);Bytes=checked((int)held.Length);Sha=Hash(Self);
   Check(Bytes>0&&Bytes<=10*1024*1024&&Sha==NormalizeSha(Environment.GetEnvironmentVariable("DUAL_CUSTODY_REVIEWED_APPHOST_SHA256")),"reviewed-self-pin");
   PayloadPin();Mark("entry-account-session");using var identity=WindowsIdentity.GetCurrent();Sid=identity.User?.Value??"";Check(Sid.StartsWith("S-1-",StringComparison.Ordinal)&&ProcessIdToSessionId(OwnPid,out Session),"own-session");
   if(args.SequenceEqual(new[]{"--fixed-dual-custody-reviewed"})){Mark("driver-pure-protocol");int pure=ProtocolTests.Run();Console.Error.WriteLine("Pure protocol assertions: "+pure);return Driver();}
   Check(args.Length==3&&int.TryParse(args[1],out int ci)&&Enum.IsDefined(typeof(Scenario),ci)&&Guid.TryParseExact(args[2],"N",out Guid n)&&n.ToString("N")==args[2],"fixed-role-args");
   // Parse after guard so no unbounded arguments or arbitrary paths are accepted.
   var c=(Scenario)int.Parse(args[1]);Guid nonce=Guid.ParseExact(args[2],"N");
   CurrentCase=c;CurrentNonce=nonce;RoleName=args[0] switch {"supervisor"=>"supervisor","guard"=>"guard","candidate"=>"candidate","descendant"=>"other-member","foreign"=>"foreign","idle"=>"idle",_=>"unknown"};
   return args[0] switch {"supervisor"=>Supervisor(c,nonce),"guard"=>Guard(c,nonce),"candidate"=>Candidate(c,nonce,false),"descendant"=>Candidate(c,nonce,true),"foreign" when c==Scenario.ForeignPeer=>Foreign(nonce),"idle" when c==Scenario.ForeignPeer=>Idle(nonce),_=>125};
  }catch(Exception ex){string reason=SafeReason(ex);if(CurrentCase.HasValue&&CurrentNonce.HasValue)FailureFile(RoleName,CurrentCase.Value,CurrentNonce.Value,reason);
   else Console.WriteLine(JsonSerializer.Serialize(new{failureSchema=1,kind="driver-failure",scenario=CurrentCase?.ToString(),role="driver",stage=Stage,reason,caseReceiptScopeKnown=false,lastIdentity=LastIdentity,lastAccountSession=LastAccountSession,qualified=false,syntheticOnly=true}));return 2;}
 }
}
