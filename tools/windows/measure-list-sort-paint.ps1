[CmdletBinding(DefaultParameterSetName='Measure')]
param(
 [Parameter(Mandatory,ParameterSetName='Measure')][ValidateRange(1,2147483647)][int]$ProcessId,
 [Parameter(Mandatory,ParameterSetName='Measure')][ValidateRange(2,100000)][int]$ExpectedRows,
 [Parameter(ParameterSetName='Measure')][ValidateRange(20,100)][int]$Samples=20,
 [Parameter(ParameterSetName='Measure')][ValidateRange(10,5000)][int]$MaxP95Ms=50,
 [Parameter(ParameterSetName='Measure')][ValidateRange(80,640)][int]$RegionWidth=300,
 [Parameter(ParameterSetName='Measure')][ValidateRange(8,64)][int]$RegionHeight=15,
 [Parameter(ParameterSetName='Measure')][switch]$PhaseDiagnostics,
 [Parameter(ParameterSetName='Measure')][switch]$VerifySyntheticRanks,
 [Parameter(ParameterSetName='Measure')][string]$ExpectedFixtureExecutable,
 [Parameter(ParameterSetName='Measure')][ValidatePattern('^[A-Fa-f0-9]{64}$')][string]$ExpectedFixtureSha256,
 [Parameter(ParameterSetName='Measure')][long]$ExpectedFixtureStartUtcTicks,
 [Parameter(ParameterSetName='Measure')][ValidateRange(1,2147483647)][int]$ExpectedFixtureSessionId,
 [Parameter(ParameterSetName='Measure')][ValidateSet(0,100)][int]$IdleSamples=0,
 [Parameter(Mandatory,ParameterSetName='Measure')][switch]$UseDisposableDesktop,
 [Parameter(Mandatory,ParameterSetName='SelfTest')][switch]$SelfTest,
 [Parameter(Mandatory,ParameterSetName='InteropSelfTest')][switch]$InteropSelfTest
)
$ErrorActionPreference='Stop'
function Percentile([double[]]$Values,[double]$P) {
 $sorted=@($Values | Sort-Object)
 [math]::Round($sorted[[int][math]::Ceiling($sorted.Count*$P)-1],2)
}
if($SelfTest){
 if((Percentile (20..1) .95) -ne 19){throw 'Percentile self-test failed'}
 'PASS: nearest-rank self-test (no screen or input access)'
 return
}
if(($VerifySyntheticRanks -or $IdleSamples) -and !$PhaseDiagnostics){throw 'Rank and idle checks require -PhaseDiagnostics.'}
$pinNames=@('ExpectedFixtureExecutable','ExpectedFixtureSha256','ExpectedFixtureStartUtcTicks','ExpectedFixtureSessionId')
$pinCount=@($pinNames | Where-Object {$PSBoundParameters.ContainsKey($_)}).Count
if($VerifySyntheticRanks -and ($pinCount -ne 4 -or $ExpectedFixtureStartUtcTicks -le 0)){throw 'Rank checks require all four exact fixture identity pins.'}
if(!$VerifySyntheticRanks -and $pinCount){throw 'Fixture identity pins require -VerifySyntheticRanks.'}
if($VerifySyntheticRanks -and $ExpectedRows -gt 99999){throw 'Synthetic ranks fit five digits.'}
if(!$InteropSelfTest -and ($PSVersionTable.PSEdition -ne 'Desktop' -or !$UseDisposableDesktop -or ![Environment]::UserInteractive)){throw 'Use Windows PowerShell 5.1 in a disposable interactive desktop.'}
Add-Type -ReferencedAssemblies System.Drawing.dll @'
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading; using System.Text;

public static class ListSortPaintProbe {
 [StructLayout(LayoutKind.Sequential)] public struct Rect { public int L,T,R,B; }
 [StructLayout(LayoutKind.Sequential)] public struct Point { public int X,Y; }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] private static extern IntPtr FindWindowEx(IntPtr parent,IntPtr after,string cls,string title);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] private static extern int GetClassName(IntPtr h,StringBuilder name,int cap);
 public static IntPtr FindList(IntPtr window){
  if(window==IntPtr.Zero)return IntPtr.Zero;
  var result=IntPtr.Zero;var h=IntPtr.Zero;
  var name=new StringBuilder(256);
  while((h=FindWindowEx(window,h,null,null))!=IntPtr.Zero){
   name.Clear();GetClassName(h,name,name.Capacity);
   var s=name.ToString();
   if(s=="SysListView32"||s.StartsWith("WindowsForms10.SysListView32.",StringComparison.Ordinal)){
    if(result!=IntPtr.Zero)throw new InvalidOperationException("Target exposes multiple lists.");
    result=h;
   }
  }
  return result;
 }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)]
 private static extern IntPtr SendMessageTimeout(IntPtr h,uint message,IntPtr wp,IntPtr lp,uint flags,uint timeout,out UIntPtr result);
 [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] private static extern IntPtr WindowFromPoint(Point point);
 [DllImport("user32.dll")] private static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")] private static extern void mouse_event(uint flags,uint dx,uint dy,uint data,UIntPtr extra);
 [DllImport("user32.dll")] private static extern bool GetWindowRect(IntPtr h,out Rect bounds);
 [DllImport("user32.dll")] private static extern int GetDoubleClickTime();
 [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr ctx);
 private static long ReadMessage(IntPtr h,uint message){
  UIntPtr result;
  if(SendMessageTimeout(h,message,IntPtr.Zero,IntPtr.Zero,2,350,out result)==IntPtr.Zero)
   throw new InvalidOperationException("Native list did not respond.");
  return unchecked((long)result.ToUInt64());
 }
 [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern IntPtr OpenProcess(uint access,bool inherit,uint pid);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern IntPtr VirtualAllocEx(IntPtr p,IntPtr addr,UIntPtr size,uint alloc,uint protect);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool VirtualFreeEx(IntPtr p,IntPtr addr,UIntPtr size,uint type);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool CloseHandle(IntPtr p);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool WriteProcessMemory(IntPtr p,IntPtr addr,byte[] data,UIntPtr len,out UIntPtr used);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool ReadProcessMemory(IntPtr p,IntPtr addr,byte[] data,UIntPtr len,out UIntPtr used);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool IsWow64Process2(IntPtr process,out ushort machine,out ushort nativeMachine);
 private static byte[] BuildItem(long destination){
  byte[] item=new byte[88];
  Array.Copy(BitConverter.GetBytes(destination),0,item,24,8);
  Array.Copy(BitConverter.GetBytes(128),0,item,32,4);
  return item;
 }
 private static int ParseRank(string label,int expected){
  const string prefix="Synthetic sort probe ";
  if(label.Length!=26||!label.StartsWith(prefix,StringComparison.Ordinal))throw new InvalidOperationException("Unexpected owned synthetic label.");
  int rank=0;
  foreach(char c in label.Substring(prefix.Length)){
   if(c<'0'||c>'9')throw new InvalidOperationException("Unexpected owned synthetic rank.");
   rank=rank*10+(c-'0');
  }
  if(rank<1||rank>expected)throw new InvalidOperationException("Synthetic rank out of range.");
  return rank;
 }
 public static void TestInterop(){
  if(ParseRank("Synthetic sort probe 00001",1000)!=1||ParseRank("Synthetic sort probe 01000",1000)!=1000)throw new InvalidOperationException("Rank self-test.");
  foreach(string bad in new[]{"Synthetic sort probe 00000","Synthetic sort probe 01001","Synthetic sort probe +0001","Synthetic sort probe 0001","Other label 00001"}){
   bool rejected=false;
   try{ParseRank(bad,1000);}catch(InvalidOperationException){rejected=true;}
   if(!rejected)throw new InvalidOperationException("Invalid rank accepted.");
  }
  var samplePin=new FixturePin{Path=@"C:\fixture\control.exe",StartUtcTicks=12345,Session=2};
  if(!MatchesIdentity(@"c:\FIXTURE\control.exe",12345,2,samplePin)||
     MatchesIdentity(@"C:\fixture\different.exe",12345,2,samplePin)||
     MatchesIdentity(samplePin.Path,12346,2,samplePin)||MatchesIdentity(samplePin.Path,12345,3,samplePin))
   throw new InvalidOperationException("Fixture identity self-test.");
  // Read-only identity API smoke check of this process, never a target list.
  using(var self=Process.GetCurrentProcess()){
   var actual=new FixturePin{Path=self.MainModule.FileName,StartUtcTicks=self.StartTime.ToUniversalTime().Ticks,Session=(uint)self.SessionId};
   var handle=OpenProcess(0x1000,false,(uint)self.Id);
   if(handle==IntPtr.Zero)throw new InvalidOperationException("Self identity handle failed.");
   try{VerifyIdentity(handle,(uint)self.Id,actual);}
   finally{CloseHandle(handle);}
  }
  var item=BuildItem(0x123456789);
  if(item.Length!=88||BitConverter.ToInt64(item,24)!=0x123456789||BitConverter.ToInt32(item,32)!=128)throw new InvalidOperationException("LVITEMW x64 layout.");
 }
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] private static extern bool QueryFullProcessImageName(IntPtr process,uint flags,StringBuilder name,ref uint size);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool GetProcessTimes(IntPtr process,out long creation,out long exit,out long kernel,out long user);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool GetExitCodeProcess(IntPtr process,out uint code);
 [DllImport("kernel32.dll",SetLastError=true)] private static extern bool ProcessIdToSessionId(uint pid,out uint session);
 public sealed class FixturePin {
  public string Path; public long StartUtcTicks; public uint Session;
 }
 public static bool MatchesIdentity(string path,long start,uint session,FixturePin pin){
  return pin!=null&&pin.StartUtcTicks==start&&pin.Session==session&&
   String.Equals(path,pin.Path,StringComparison.OrdinalIgnoreCase);
 }
 private static void VerifyIdentity(IntPtr process,uint pid,FixturePin pin){
  long creation,exit,kernel,user; uint session,code;
  var path=new StringBuilder(32768);uint size=(uint)path.Capacity;
  if(!GetExitCodeProcess(process,out code)||code!=259||!GetProcessTimes(process,out creation,out exit,out kernel,out user)||
     !ProcessIdToSessionId(pid,out session)||
     !QueryFullProcessImageName(process,0,path,ref size)||
     !MatchesIdentity(path.ToString(),DateTime.FromFileTimeUtc(creation).Ticks,session,pin))
   throw new InvalidOperationException("Synthetic fixture identity changed or is unavailable.");
 }
 private static int Rank(IntPtr list,int row,int expected,uint ownedPid,FixturePin pin){
  if(IntPtr.Size!=8)throw new InvalidOperationException("x64 observer required.");
  uint pid;GetWindowThreadProcessId(list,out pid);
  var name=new StringBuilder(256);GetClassName(list,name,name.Capacity);
  if(pid==0||pid!=ownedPid||name.ToString()!="SysListView32")throw new InvalidOperationException("A direct owned native list is required for rank checks.");
  IntPtr process=OpenProcess(0x1038,false,pid);
  if(process==IntPtr.Zero)throw new InvalidOperationException("Owned process scratch access failed.");
  IntPtr mem=IntPtr.Zero;
  bool safeToFree=true;
  try{
   VerifyIdentity(process,pid,pin);
   ushort machine,nativeMachine;
   if(!IsWow64Process2(process,out machine,out nativeMachine)||machine!=0||nativeMachine!=0x8664)
    throw new InvalidOperationException("Native x64 target required.");
   mem=VirtualAllocEx(process,IntPtr.Zero,(UIntPtr)512,0x3000,4);
   if(mem==IntPtr.Zero)throw new InvalidOperationException("Owned LVITEMW scratch allocation failed.");
   IntPtr dest=IntPtr.Add(mem,128);
   byte[] item=BuildItem(dest.ToInt64());
   UIntPtr n;
   if(!WriteProcessMemory(process,mem,item,(UIntPtr)item.Length,out n)||n.ToUInt64()!=(ulong)item.Length)
    throw new InvalidOperationException("Owned LVITEMW scratch write failed.");
   UIntPtr count;
   // On timeout the receiver may still consume the pointer. Leave its bounded
   // scratch allocated until the disposable target exits rather than free it early.
   safeToFree=false;
   if(SendMessageTimeout(list,4211,new IntPtr(row),mem,3,350,out count)==IntPtr.Zero)
    throw new InvalidOperationException("Native rank text query timeout; stop the disposable fixture.");
   safeToFree=true;
   if(count.ToUInt64()!=26)throw new InvalidOperationException("Unexpected synthetic rank label length.");
   var buffer=new byte[256];
   if(!ReadProcessMemory(process,dest,buffer,(UIntPtr)buffer.Length,out n)||n.ToUInt64()!=(ulong)buffer.Length)
    throw new InvalidOperationException("Native rank scratch read failed.");
   return ParseRank(Encoding.Unicode.GetString(buffer,0,(int)count.ToUInt64()*2),expected);
  }finally{
   bool freed=mem==IntPtr.Zero||!safeToFree||VirtualFreeEx(process,mem,UIntPtr.Zero,0x8000);
   CloseHandle(process);
   if(!freed)throw new InvalidOperationException("Cannot free rank scratch; stop the disposable fixture.");
  }
 }
 public sealed class Phase {
  public int index,first_rank,last_rank;public uint before_hash,after_hash;public long click_qpc,down_return_qpc,up_return_qpc,first_copy_begin_qpc,first_copy_end_qpc,first_hash_end_qpc,changed_copy_begin_qpc,changed_copy_end_qpc,changed_hash_end_qpc;public int captures;
 }
 public sealed class IdlePhase {public long copy_begin_qpc,copy_end_qpc,hash_end_qpc;}
 public static Phase[] LastPhases {get;private set;}
 public static IdlePhase[] LastIdle {get;private set;}
 public static double[] Measure(IntPtr window,IntPtr list,int expected,int count,int width,int height,int idle,bool diagnostics,bool verifyRanks,uint ownedPid,FixturePin pin){
  IntPtr identityHandle=IntPtr.Zero;
  try{
  if(verifyRanks){
   identityHandle=OpenProcess(0x1000,false,ownedPid);
   if(identityHandle==IntPtr.Zero)throw new InvalidOperationException("Cannot retain synthetic fixture identity.");
   VerifyIdentity(identityHandle,ownedPid,pin);
  }
  if(ReadMessage(list,4100)!=expected)throw new InvalidOperationException("Unexpected visible row count.");
  var header=new IntPtr(ReadMessage(list,4127));
  Rect h,l;
  if(header==IntPtr.Zero||!GetWindowRect(header,out h)||!GetWindowRect(list,out l)
     ||h.L+width+3>l.R||h.B+height+3>l.B)throw new InvalidOperationException("Invalid list paint region.");
  var click=new Point { X=h.L+35, Y=(h.T+h.B)/2 };
  var rowPoint=new Point { X=h.L+3, Y=h.B+3 };
  var rowFar=new Point { X=rowPoint.X+width-1, Y=rowPoint.Y+height-1 };
  Action guard=delegate {
   if(verifyRanks){
    uint windowPid,listPid;
    GetWindowThreadProcessId(window,out windowPid);GetWindowThreadProcessId(list,out listPid);
    if(windowPid!=ownedPid||listPid!=ownedPid)throw new InvalidOperationException("Synthetic fixture HWND ownership changed.");
    VerifyIdentity(identityHandle,ownedPid,pin);
   }
   if(GetForegroundWindow()!=window||WindowFromPoint(click)!=header||
      WindowFromPoint(rowPoint)!=list||WindowFromPoint(rowFar)!=list)
    throw new InvalidOperationException("The target header or first-row region is not exposed in the foreground.");
  };
  guard();
  var values=new double[count];
  var phases=new Phase[diagnostics?count:0];
  var idlePhases=new IdlePhase[idle];
  using(var bmp=new Bitmap(width,height,PixelFormat.Format24bppRgb))
  using(var g=Graphics.FromImage(bmp)){
   var buffer=new byte[((width*3+3)&~3)*height];
   long lastCopyBegin=0,lastCopyEnd=0,lastHashEnd=0;
   Func<uint> frame=delegate {
    if(diagnostics)lastCopyBegin=Stopwatch.GetTimestamp();
    g.CopyFromScreen(rowPoint.X,rowPoint.Y,0,0,new Size(width,height));
    if(diagnostics)lastCopyEnd=Stopwatch.GetTimestamp();
    var b=bmp.LockBits(new Rectangle(0,0,width,height),ImageLockMode.ReadOnly,PixelFormat.Format24bppRgb);
    try{
     Marshal.Copy(b.Scan0,buffer,0,buffer.Length);
     uint hash=2166136261;
     unchecked { for(int y=0;y<height;y++)for(int x=0;x<width*3;x++)hash=(hash^buffer[y*b.Stride+x])*16777619; }
     return hash;
    } finally {bmp.UnlockBits(b);if(diagnostics)lastHashEnd=Stopwatch.GetTimestamp();}
   };
   var watch=new Stopwatch();
   // Strict stationary admission; no click until the region stays identical.
   uint a=frame(),bhash=0,before=a;
   for(int i=0;diagnostics&&i<3;i++){Thread.Sleep(150);guard();if(frame()!=a)throw new InvalidOperationException("Stationary row changed during admission.");}
   if(verifyRanks&&(Rank(list,0,expected,ownedPid,pin)!=1||Rank(list,expected-1,expected,ownedPid,pin)!=expected))throw new InvalidOperationException("Initial synthetic ranks mismatch.");
   for(int i=0;i<idle;i++){
    guard();if(frame()!=a)throw new InvalidOperationException("Stationary row changed during idle capture.");
    idlePhases[i]=new IdlePhase{copy_begin_qpc=lastCopyBegin,copy_end_qpc=lastCopyEnd,hash_end_qpc=lastHashEnd};
   }
   for(int i=0;i<count;i++){
    guard();
    if(frame()!=before)throw new InvalidOperationException("The first-row region changed before input.");
    if(!SetCursorPos(click.X,click.Y))throw new InvalidOperationException("Cannot move the test cursor.");
    guard();
    var phase=diagnostics?new Phase{index=i+1}:null;
    watch.Restart();if(diagnostics)phase.click_qpc=Stopwatch.GetTimestamp();
    mouse_event(2,0,0,0,UIntPtr.Zero);if(diagnostics)phase.down_return_qpc=Stopwatch.GetTimestamp();
    mouse_event(4,0,0,0,UIntPtr.Zero);if(diagnostics)phase.up_return_qpc=Stopwatch.GetTimestamp();
    uint value;
    while(true){
     value=frame();if(diagnostics)phase.captures++;
     if(diagnostics&&phase.captures==1){phase.first_copy_begin_qpc=lastCopyBegin;phase.first_copy_end_qpc=lastCopyEnd;phase.first_hash_end_qpc=lastHashEnd;}
     if(value!=before)break;
     if(watch.ElapsedMilliseconds>1500)throw new InvalidOperationException("No observed paint change after sort click.");
     Thread.Sleep(1);
    }
    values[i]=watch.Elapsed.TotalMilliseconds;
    if(diagnostics){phase.changed_copy_begin_qpc=lastCopyBegin;phase.changed_copy_end_qpc=lastCopyEnd;phase.changed_hash_end_qpc=lastHashEnd;phases[i]=phase;}
    if(i==0)bhash=value;
    uint wanted=i%2==0?bhash:a;
    Thread.Sleep(Math.Max(550,GetDoubleClickTime()+30));
    guard();
    if(value!=wanted||frame()!=wanted||ReadMessage(list,4100)!=expected)
     throw new InvalidOperationException("Reversing the column sort did not restore the expected visible state.");
    if(diagnostics){phase.before_hash=before;phase.after_hash=wanted;}
    if(verifyRanks){
     phase.first_rank=Rank(list,0,expected,ownedPid,pin);phase.last_rank=Rank(list,expected-1,expected,ownedPid,pin);
     if(phase.first_rank!=(i%2==0?expected:1)||phase.last_rank!=(i%2==0?1:expected))throw new InvalidOperationException("Native rank reversal mismatch.");
    }
    before=wanted;
   }
  }
  LastPhases=phases;LastIdle=idlePhases;
  return values;
  }finally{if(identityHandle!=IntPtr.Zero)CloseHandle(identityHandle);}
 }
}
'@
if($InteropSelfTest){[ListSortPaintProbe]::TestInterop();'PASS: rank parser, fixture identity and x64 LVITEMW layout (no screen or input access)';return}
$p=Get-Process -Id $ProcessId
$fixtureStream=$null
$pin=$null
try{
 if($VerifySyntheticRanks){
  if($ExpectedFixtureExecutable -notmatch '^[A-Za-z]:[\\/]'){throw 'Synthetic fixture executable must be an absolute local path.'}
  $expected=[IO.Path]::GetFullPath($ExpectedFixtureExecutable)
  $actual=$p.MainModule.FileName
  $pin=New-Object ListSortPaintProbe+FixturePin
  $pin.Path=$expected
  $pin.StartUtcTicks=$ExpectedFixtureStartUtcTicks
  $pin.Session=[uint32]$ExpectedFixtureSessionId
  if(!$actual -or ![ListSortPaintProbe]::MatchesIdentity($actual,$p.StartTime.ToUniversalTime().Ticks,[uint32]$p.SessionId,$pin) -or
     $p.SessionId -ne [Diagnostics.Process]::GetCurrentProcess().SessionId){
   throw 'Exact synthetic fixture process identity mismatch.'
  }
  $fixtureStream=[IO.File]::Open($actual,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
  $sha=[Security.Cryptography.SHA256]::Create()
  try{$observed=[BitConverter]::ToString($sha.ComputeHash($fixtureStream)).Replace('-','')}
  finally{$sha.Dispose()}
  if($observed -ne $ExpectedFixtureSha256){throw 'Exact synthetic fixture executable hash mismatch.'}
 }
 [void][ListSortPaintProbe]::SetProcessDpiAwarenessContext([IntPtr](-4))
 $win=$p.MainWindowHandle
 $list=[ListSortPaintProbe]::FindList($win)
 if($win -eq [IntPtr]::Zero -or $list -eq [IntPtr]::Zero){throw 'Target has no direct native list.'}
 $times=[ListSortPaintProbe]::Measure($win,$list,$ExpectedRows,$Samples,$RegionWidth,$RegionHeight,$IdleSamples,[bool]$PhaseDiagnostics,[bool]$VerifySyntheticRanks,[uint32]$ProcessId,$pin)
}finally{
 if($fixtureStream){$fixtureStream.Dispose()}
 $p.Dispose()
}
$p95=Percentile $times .95
$result=[ordered]@{
 method='header click to first changed, stable painted row with alternating reversal';
 rows=$ExpectedRows; dpi=[ListSortPaintProbe]::GetDpiForWindow($win);
 samples=$Samples; p50_ms=(Percentile $times .5); p95_ms=$p95;
 max_p95_ms=$MaxP95Ms; pass=($p95-le$MaxP95Ms)
}
if($PhaseDiagnostics){
 $result.raw_samples_ms=@($times)
 $result.qpc_frequency=[Diagnostics.Stopwatch]::Frequency
 $result.phase_samples=@([ListSortPaintProbe]::LastPhases)
 $result.idle_phase_samples=@([ListSortPaintProbe]::LastIdle)
 $result.synthetic_ranks_verified=[bool]$VerifySyntheticRanks
}
[pscustomobject]$result
