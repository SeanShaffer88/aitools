using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;
// Source-only proposal: exact candidate is created suspended, assigned to a
// fresh anonymous non-inheritable job with KILL_ON_JOB_CLOSE and no breakaway via atomic JOB_LIST at creation,
// then resumed only after native membership proof. No existing process added.
internal sealed class OwnedCaptureJob : IDisposable {
 [StructLayout(LayoutKind.Sequential)] struct BasicLimits {
  public long ProcessTime,JobTime;public uint Flags;public UIntPtr MinWorkingSet,MaxWorkingSet;
  public uint ActiveLimit;public UIntPtr Affinity;public uint Priority,Scheduling;
 }
 [StructLayout(LayoutKind.Sequential)] struct IoCounters {public ulong ReadOps,WriteOps,OtherOps,ReadBytes,WriteBytes,OtherBytes;}
 [StructLayout(LayoutKind.Sequential)] struct ExtendedLimits {
  public BasicLimits Basic;public IoCounters Io;public UIntPtr ProcessMemory,JobMemory,PeakProcess,PeakJob;
 }
 [StructLayout(LayoutKind.Sequential)] struct Accounting {
  public long TotalUser,TotalKernel,PeriodUser,PeriodKernel;public uint PageFaults,TotalProcesses,ActiveProcesses,TerminatedProcesses;
 }
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct Startup {
  public int Size;public string? Reserved,Desktop,Title;public uint X,Y,XSize,YSize,XCount,YCount,Fill,Flags;
  public ushort Show,Reserved2Count;public IntPtr Reserved2,StdIn,StdOut,StdErr;
 }
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct StartupEx {public Startup StartupInfo;public IntPtr AttributeList;}
 [StructLayout(LayoutKind.Sequential)] struct ProcessInfo {public IntPtr Process,Thread;public uint Pid,Tid;}
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern SafeFileHandle CreateJobObjectW(IntPtr attr,string? name);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool SetInformationJobObject(SafeFileHandle j,int cls,ref ExtendedLimits p,uint size);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool QueryInformationJobObject(SafeFileHandle j,int cls,out Accounting p,uint size,out uint returned);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool InitializeProcThreadAttributeList(IntPtr list,uint count,uint flags,ref UIntPtr size);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool UpdateProcThreadAttribute(IntPtr list,uint flags,UIntPtr attribute,IntPtr value,UIntPtr size,IntPtr previous,IntPtr returned);
 [DllImport("kernel32.dll")] static extern void DeleteProcThreadAttributeList(IntPtr list);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool IsProcessInJob(SafeProcessHandle p,SafeFileHandle j,out bool member);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateJobObject(SafeFileHandle j,uint code);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)] static extern bool CreateProcessW(string app,StringBuilder cmd,IntPtr pa,IntPtr ta,bool inherit,uint flags,IntPtr env,string cwd,ref StartupEx startup,out ProcessInfo pi);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint ResumeThread(SafeFileHandle t);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetExitCodeProcess(SafeProcessHandle p,out uint code);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateProcess(IntPtr p,uint code);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr h,uint ms);
 [DllImport("kernel32.dll",SetLastError=true)] static extern uint GetProcessId(IntPtr p);
 [DllImport("kernel32.dll",SetLastError=true)] static extern bool CloseHandle(IntPtr h);
 readonly SafeFileHandle job=CreateJobObjectW(IntPtr.Zero,null);
 // Immediately retained native handles if managed wrappers cannot be created.
 // A native call exception is sticky unknown, never an affirmative Empty.
 IntPtr rawChild,rawThread; bool creationUnknown,childCreated;
 internal delegate bool SupervisorAdmission(SafeFileHandle ownJob,SafeProcessHandle ownChild,uint pid);
 SafeFileHandle? thread;
 internal SafeProcessHandle? Child {get;private set;}
 internal uint Pid {get;private set;}
 internal bool Assigned {get;private set;}
 internal bool Started {get;private set;}
 internal int Error {get;private set;}
 internal OwnedCaptureJob(){
  if(job.IsInvalid){Error=Marshal.GetLastWin32Error();return;}
  var limits=new ExtendedLimits{Basic=new BasicLimits{Flags=0x2000}}; // KILL_ON_JOB_CLOSE only
  if(!SetInformationJobObject(job,9,ref limits,(uint)Marshal.SizeOf<ExtendedLimits>()))Error=Marshal.GetLastWin32Error();
 }
 static string Quote(string token){
  if(token.Contains('"')||token.Contains('\0')||token.EndsWith('\\'))throw new ArgumentException("Unsupported exact QA arg");
  return '"'+token+'"';
 }
 internal bool Start(string exe,IEnumerable<string> argv,string sha,int bytes,long notBefore,SupervisorAdmission? supervisor=null){
  if(Error!=0||job.IsInvalid||Child is not null||creationUnknown||childCreated)return false;
  try{
   var cmd=new StringBuilder(string.Join(" ",new[]{exe}.Concat(argv).Select(Quote)));
   // Windows SDK 10.0.28000.0: JobList enum 13 | input 0x20000.
   // EXTENDED_STARTUPINFO_PRESENT 0x80000 + CREATE_SUSPENDED 4 +
   // DETACHED_PROCESS 0x00000008. No separate assignment or fallback.
   UIntPtr attributeBytes=UIntPtr.Zero;
   if(InitializeProcThreadAttributeList(IntPtr.Zero,1,0,ref attributeBytes)||
      Marshal.GetLastWin32Error()!=122||attributeBytes.ToUInt64()==0||attributeBytes.ToUInt64()>65536){Error=1;return false;}
   IntPtr list=IntPtr.Zero,jobArray=IntPtr.Zero;bool initialized=false,held=false;
   try{
    list=Marshal.AllocHGlobal(checked((int)attributeBytes.ToUInt64()));
    if(!InitializeProcThreadAttributeList(list,1,0,ref attributeBytes)){Error=Marshal.GetLastWin32Error();return false;}
    initialized=true;
    job.DangerousAddRef(ref held);
    if(!held){Error=1;return false;}
    jobArray=Marshal.AllocHGlobal(IntPtr.Size);
    Marshal.WriteIntPtr(jobArray,job.DangerousGetHandle());
    if(!UpdateProcThreadAttribute(list,0,new UIntPtr(0x2000du),jobArray,new UIntPtr((uint)IntPtr.Size),IntPtr.Zero,IntPtr.Zero)){Error=Marshal.GetLastWin32Error();return false;}
    var startup=new StartupEx{StartupInfo=new Startup{Size=Marshal.SizeOf<StartupEx>()},AttributeList=list};
    creationUnknown=true;
    bool made=CreateProcessW(exe,cmd,IntPtr.Zero,IntPtr.Zero,false,0x0008000C,IntPtr.Zero,
        Path.GetDirectoryName(exe)!,ref startup,out var pi);
    if(!made){creationUnknown=false;Error=Marshal.GetLastWin32Error();return false;}
    // Capture exact raw ownership before deleting the attribute list.
    rawChild=pi.Process;rawThread=pi.Thread;Pid=pi.Pid;childCreated=true;creationUnknown=false;
    if(rawChild==IntPtr.Zero||rawThread==IntPtr.Zero||Pid==0){creationUnknown=true;Error=1;return false;}
    Child=new SafeProcessHandle(rawChild,true);rawChild=IntPtr.Zero;
    thread=new SafeFileHandle(rawThread,true);rawThread=IntPtr.Zero;
    // Assignment is native atomic creation attribute. Verify independently
    // before any resume; never call AssignProcessToJobObject on this path.
    Assigned=IsProcessInJob(Child,job,out bool assigned)&&assigned;
   }finally{
    if(initialized)DeleteProcThreadAttributeList(list);
    if(jobArray!=IntPtr.Zero)Marshal.FreeHGlobal(jobArray);
    if(list!=IntPtr.Zero)Marshal.FreeHGlobal(list);
    if(held)job.DangerousRelease();
   }
   if(!Member()||ActiveCount()!=1||ProcessIdentity.Read(Child,Pid,0,notBefore,exe,sha,bytes).State!=ProcessIdentity.Status.Verified){Error=1;return false;}
      // Deliberately no default admission: no actual candidate may resume until an
   // independently launched, authenticated supervisor has retained exact duplicates.
   if(supervisor is null||!supervisor(job,Child,Pid)||!Member()||ActiveCount()!=1){Error=1;return false;}
   if(ResumeThread(thread)!=1){Error=Marshal.GetLastWin32Error();if(Error==0)Error=1;return false;}
   Started=true;thread.Dispose();thread=null;return true;
  }catch{Error=1;return false;}
 }
 internal bool Member()=>Child is not null&&Assigned&&IsProcessInJob(Child,job,out bool yes)&&yes;
 internal uint? ActiveCount()=>!job.IsInvalid&&QueryInformationJobObject(job,1,out var info,(uint)Marshal.SizeOf<Accounting>(),out var size)&&size==(uint)Marshal.SizeOf<Accounting>()?info.ActiveProcesses:null;
 internal bool ChildExited()=>!creationUnknown&&childCreated&&(Child is not null?ProcessIdentity.ConfirmedExited(Child):rawChild!=IntPtr.Zero&&WaitForSingleObject(rawChild,0)==0);
 internal bool Empty()=>!creationUnknown&&ActiveCount()==0&&(!childCreated||ChildExited());
 internal int? ExitCode()=>Child is not null&&ChildExited()&&GetExitCodeProcess(Child,out uint n)?unchecked((int)n):null;
 internal bool Stop(){
  if(Empty())return true;
  // Fresh owned job is the atomic containment target even if CreateProcessW
  // result is unknown. Also stop exact retained suspended handle if present
  // and membership cannot be demonstrated. Never target any PID lookup.
  bool jobStop=!job.IsInvalid&&TerminateJobObject(job,0x5151);
  bool childStop=true;
  if(Child is not null&&!ChildExited())childStop=ProcessIdentity.StopLaunched(Child,Pid);
  else if(rawChild!=IntPtr.Zero&&Pid!=0&&GetProcessId(rawChild)==Pid&&WaitForSingleObject(rawChild,0)!=0)
      childStop=TerminateProcess(rawChild,0x5151);
  return jobStop&&childStop;
 }
 internal static void ValidateX64Layout(){
  if(IntPtr.Size!=8||Marshal.SizeOf<Startup>()!=104||Marshal.SizeOf<StartupEx>()!=112||
     Marshal.OffsetOf<StartupEx>(nameof(StartupEx.AttributeList)).ToInt32()!=104||
     Marshal.SizeOf<ProcessInfo>()!=24||Marshal.SizeOf<BasicLimits>()!=64||
     Marshal.SizeOf<ExtendedLimits>()!=144||Marshal.SizeOf<Accounting>()!=48)
     throw new InvalidOperationException("Native layout mismatch");
 }
 public void Dispose(){
  // A caller must not reveal/close cover unless Empty() was independently proven.
  // KILL_ON_JOB_CLOSE is a last-resort crash cleanup, not proof of exit.
  if(!Empty())throw new InvalidOperationException("Owned job exit is not proven"); thread?.Dispose();Child?.Dispose();if(rawThread!=IntPtr.Zero)CloseHandle(rawThread);if(rawChild!=IntPtr.Zero)CloseHandle(rawChild);job.Dispose();
 }
}



