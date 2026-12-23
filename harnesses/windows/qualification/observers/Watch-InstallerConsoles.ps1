# SPDX-License-Identifier: MIT
# Observe visible native console/Terminal windows in an isolated Windows 11 guest.
# Never run against the host or a real user's session. No command lines or contents read.
param(
 [Parameter(Mandatory)][string]$Scratch,
 [ValidateRange(20,900)][int]$TimeoutSeconds=300
)
$ErrorActionPreference='Stop'
# Guest-only admission mirrors WQLAB ordinary-user scope. Host-side isolation
# (NIC removal, shared folders, clipboard, drag/drop, USB) still needs review.
$os=Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$system=Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\SystemInformation'
$identity=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if([int]$os.CurrentBuildNumber -lt 22000 -or $system.SystemProductName -cne 'VirtualBox' -or
   $env:PROCESSOR_ARCHITECTURE -cne 'AMD64' -or ![Environment]::UserInteractive -or
   $identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
 throw 'Offline interactive ordinary-user Windows 11 x64 VirtualBox only.'
}
$net=@([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object {
 ($_.OperationalStatus -eq 'Up' -and $_.NetworkInterfaceType -ne 'Loopback') -or
 $_.NetworkInterfaceType -in @('Ethernet','Wireless80211')
})
if($net.Count){throw 'Remove network adapters and disconnect all non-loopback networking.'}
function Get-EmptyObserverScratch([string]$Path){
 $candidate=Get-Item -LiteralPath $Path -Force
 if(!$candidate.PSIsContainer){throw 'Ordinary existing scratch directory required.'}
 $ancestor=$candidate
 while($null -ne $ancestor){
  if($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Reparse point in scratch ancestry.'}
  $ancestor=$ancestor.Parent
 }
 if(@(Get-ChildItem -LiteralPath $candidate.FullName -Force).Count){throw 'Observer scratch must be entirely empty, including hidden entries.'}
 return $candidate
}
$dir=Get-EmptyObserverScratch $Scratch
Add-Type -TypeDefinition @"
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Threading;

public static class InstallerConsoleObserver {
 const uint EVENT_SYSTEM_FOREGROUND=3, EVENT_OBJECT_SHOW=0x8002, EVENT_OBJECT_HIDE=0x8003;
 const uint GA_ROOT=2, DWMWA_CLOAKED=14, PM_REMOVE=1;
 delegate bool EnumProc(IntPtr h, IntPtr l);
 delegate void EventProc(IntPtr hook,uint ev,IntPtr h,int obj,int child,uint thread,uint time);
 [StructLayout(LayoutKind.Sequential)] struct RECT {public int left,top,right,bottom;}
 [StructLayout(LayoutKind.Sequential)] struct MSG {public IntPtr hwnd;public uint message;public UIntPtr wParam;public IntPtr lParam;public uint time;public int x,y;public uint lPrivate;}
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc p,IntPtr l);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out RECT r);
 [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder b,int n);
 [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint min,uint max,IntPtr module,EventProc cb,uint pid,uint tid,uint flags);
 [DllImport("user32.dll")] static extern bool UnhookWinEvent(IntPtr hook);
 [DllImport("user32.dll")] static extern bool PeekMessage(out MSG msg,IntPtr hwnd,uint min,uint max,uint remove);
 [DllImport("user32.dll")] static extern bool TranslateMessage(ref MSG msg);
 [DllImport("user32.dll")] static extern IntPtr DispatchMessage(ref MSG msg);
 [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr hwnd,uint attr,out int value,int size);
 static void CheckOutputParent(string path) {
  DirectoryInfo p=new DirectoryInfo(Path.GetDirectoryName(path));
  while(p!=null){if(!p.Exists||(p.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Unsafe observer output parent");p=p.Parent;}
 }
 static FileStream OpenNew(string path){CheckOutputParent(path);return new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read);}
 static void WriteNewText(string path,string value){using(StreamWriter writer=new StreamWriter(OpenNew(path),new UTF8Encoding(false)))writer.Write(value);}
 static string J(string text) {
  StringBuilder b=new StringBuilder("\"");
  foreach(char c in text){if(c=='"'||c=='\\'){b.Append('\\');b.Append(c);}else if(c<32){b.Append("\\u");b.Append(((int)c).ToString("x4"));}else b.Append(c);}
  return b.Append('"').ToString();
 }
 static string B(bool x){return x?"true":"false";}
 static string Time(){return DateTime.UtcNow.ToString("o");}
 class Window {
  public IntPtr Handle; public uint Pid;public string Class,Image,Key;public bool Visible,StyleVisible,Cloaked;public int Width,Height;
 }
 static Window Inspect(IntPtr h) {
  if(h==IntPtr.Zero||GetAncestor(h,GA_ROOT)!=h)return null;
  StringBuilder c=new StringBuilder(256);if(GetClassName(h,c,c.Capacity)==0)return null;
  string cls=c.ToString();uint pid;GetWindowThreadProcessId(h,out pid);
  if(pid==0)return null;
  string image="";
  try{using(Process p=Process.GetProcessById((int)pid))image=p.ProcessName+".exe";}catch{}
  string lower=image.ToLowerInvariant(), cl=cls.ToLowerInvariant();
  bool candidate=cl=="consolewindowclass"||cl=="cascadia_hosting_window_class"||cl=="pseudoconsolewindow"||
    lower=="windowsterminal.exe"||lower=="openconsole.exe"||lower=="conhost.exe"||
    lower=="cmd.exe"||lower=="powershell.exe"||lower=="pwsh.exe"||lower=="wsl.exe"||lower=="wt.exe";
  if(!candidate)return null;
  bool style=IsWindowVisible(h);RECT r;bool hasRect=GetWindowRect(h,out r);int cloak=0;bool cloaked=DwmGetWindowAttribute(h,DWMWA_CLOAKED,out cloak,4)==0&&cloak!=0;
  int width=hasRect?Math.Max(0,r.right-r.left):0,height=hasRect?Math.Max(0,r.bottom-r.top):0;
  return new Window {Handle=h,Pid=pid,Class=cls,Image=image,StyleVisible=style,Cloaked=cloaked,
   Visible=style&&!cloaked&&width>0&&height>0,Width=width,Height=height,Key=h.ToInt64().ToString("X")+":"+pid+":"+cls};
 }
 class Session {
  readonly string dir; readonly int timeout; readonly Stopwatch clock=Stopwatch.StartNew();
  readonly HashSet<string> initialVisible=new HashSet<string>();
  readonly HashSet<string> newlyVisible=new HashSet<string>();
  readonly Dictionary<string,bool> known=new Dictionary<string,bool>();
  readonly HashSet<string> showSignals=new HashSet<string>();
  int rows,callbackFailures;bool boundedOut;StreamWriter log;
  EventProc eventCallback;EnumProc enumCallback;
  IntPtr showHook,foregroundHook;
  public Session(string path,int seconds){dir=path;timeout=seconds;}
  void Write(Window w,string evt,uint eventMs,bool baseline){
   if(rows>=12000){boundedOut=true;return;}rows++;
   log.WriteLine("{\"kind\":\"window\",\"utc\":"+J(Time())+",\"elapsed_ms\":"+clock.ElapsedMilliseconds+
    ",\"event\":"+J(evt)+",\"event_tick_ms\":"+eventMs+",\"handle\":"+J(w.Handle.ToInt64().ToString("X"))+
    ",\"pid\":"+w.Pid+",\"image\":"+J(w.Image)+",\"class\":"+J(w.Class)+
    ",\"visibility\":"+B(w.Visible)+",\"style_visible\":"+B(w.StyleVisible)+",\"cloaked\":"+B(w.Cloaked)+
    ",\"width\":"+w.Width+",\"height\":"+w.Height+",\"baseline\":"+B(baseline)+"}");
  }
  void Observe(Window w,string evt,uint eventMs,bool initial){
   if(w==null)return;
   if(initial&&w.Visible)initialVisible.Add(w.Key);
   bool baseline=initialVisible.Contains(w.Key);
   bool before;bool seen=known.TryGetValue(w.Key,out before);
   if(w.Visible&&!baseline)newlyVisible.Add(w.Key);
   if(evt=="hook-show"&&!baseline)showSignals.Add(w.Key);
   if(initial||!seen||before!=w.Visible||evt=="hook-show"||evt=="hook-hide"||evt=="hook-foreground")Write(w,evt,eventMs,baseline);
   known[w.Key]=w.Visible;
  }
  bool Enumerate(IntPtr h,IntPtr mode){
   try{Observe(Inspect(h),mode==IntPtr.Zero?"poll":"baseline",0,mode!=IntPtr.Zero);}catch{callbackFailures++;}return true;
  }
  void OnEvent(IntPtr hook,uint evt,IntPtr h,int obj,int child,uint t,uint ms){
   if(obj!=0||child!=0)return;
   try{Observe(Inspect(h),evt==EVENT_OBJECT_SHOW?"hook-show":evt==EVENT_OBJECT_HIDE?"hook-hide":"hook-foreground",ms,false);}catch{callbackFailures++;}
  }
  public void Run(){
   string reason="timeout";bool hooksOk=false;
   using(log=new StreamWriter(OpenNew(Path.Combine(dir,"events.jsonl")),new UTF8Encoding(false))){
    log.AutoFlush=true;eventCallback=OnEvent;enumCallback=Enumerate;
    try{
     EnumWindows(enumCallback,new IntPtr(1));
     showHook=SetWinEventHook(EVENT_OBJECT_SHOW,EVENT_OBJECT_HIDE,IntPtr.Zero,eventCallback,0,0,0);
     foregroundHook=SetWinEventHook(EVENT_SYSTEM_FOREGROUND,EVENT_SYSTEM_FOREGROUND,IntPtr.Zero,eventCallback,0,0,0);
     hooksOk=showHook!=IntPtr.Zero&&foregroundHook!=IntPtr.Zero;
     if(!hooksOk){reason="hook-failure";return;}
     WriteNewText(Path.Combine(dir,"ready.json"),"{\"utc\":"+J(Time())+",\"hooks\":true,\"baseline_visible\":"+initialVisible.Count+"}");
     while(clock.Elapsed.TotalSeconds<timeout){
      MSG msg;while(PeekMessage(out msg,IntPtr.Zero,0,0,PM_REMOVE)){TranslateMessage(ref msg);DispatchMessage(ref msg);}
      EnumWindows(enumCallback,IntPtr.Zero);
      if(File.Exists(Path.Combine(dir,"stop"))){reason="stop";break;}
      if(boundedOut){reason="event-cap";break;}
      Thread.Sleep(15);
     }
    }finally{
     if(showHook!=IntPtr.Zero)UnhookWinEvent(showHook);
     if(foregroundHook!=IntPtr.Zero)UnhookWinEvent(foregroundHook);
     WriteNewText(Path.Combine(dir,"summary.json"),"{\"utc\":"+J(Time())+",\"ended\":"+J(reason)+
      ",\"hooks\":"+B(hooksOk)+",\"baseline_visible\":"+initialVisible.Count+",\"new_visible\":"+newlyVisible.Count+
      ",\"nonbaseline_show_signals\":"+showSignals.Count+",\"observations\":"+rows+",\"callback_failures\":"+callbackFailures+
      ",\"bounded_out\":"+B(boundedOut)+"}");
    }
   }
  }
 }
 public static void Run(string dir,int seconds){new Session(dir,seconds).Run();}
}
"@
[InstallerConsoleObserver]::Run($dir.FullName,$TimeoutSeconds)
