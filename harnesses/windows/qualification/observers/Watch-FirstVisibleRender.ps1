# SPDX-License-Identifier: MIT
# Observe first visible rendering of an exact synthetic Setup image in a clean
# Windows 11 VM. No stream or screenshot of the host or general desktop.
param(
 [Parameter(Mandatory)][string]$Setup,
 [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
 [Parameter(Mandatory)][string]$Scratch,
 [ValidateRange(15,120)][int]$TimeoutSeconds=45,
 [ValidateRange(2,15)][int]$VisibleSeconds=3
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
$target=Get-Item -LiteralPath $Setup
if($target.PSIsContainer -or ($target.Attributes -band [IO.FileAttributes]::ReparsePoint) -or (Get-FileHash -LiteralPath $target.FullName).Hash -ne $Sha256){throw 'Exact ordinary fixture executable required.'}
$targetAncestor=$target.Directory
while($null -ne $targetAncestor){
 if($targetAncestor.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Reparse point in target ancestry.'}
 $targetAncestor=$targetAncestor.Parent
}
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
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Threading;

public static class FirstRenderRecorder {
 const uint FOREGROUND=3, SHOW=0x8002, HIDE=0x8003, GA_ROOT=2, PM_REMOVE=1;
 delegate void EventProc(IntPtr hook,uint evt,IntPtr h,int obj,int child,uint thread,uint ms);
 [StructLayout(LayoutKind.Sequential)] struct R {public int Left,Top,Right,Bottom;}
 [StructLayout(LayoutKind.Sequential)] struct MSG {public IntPtr hwnd;public uint message;public UIntPtr wParam;public IntPtr lParam;public uint time;public int x,y;public uint lPrivate;}
 [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out R r);
 [DllImport("user32.dll")] static extern int GetSystemMetrics(int index);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,StringBuilder b,int n);
 [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint min,uint max,IntPtr m,EventProc cb,uint pid,uint tid,uint flags);
 [DllImport("user32.dll")] static extern bool UnhookWinEvent(IntPtr hook);
 [DllImport("user32.dll")] static extern bool PeekMessage(out MSG msg,IntPtr hwnd,uint min,uint max,uint remove);
 [DllImport("user32.dll")] static extern bool TranslateMessage(ref MSG msg);
 [DllImport("user32.dll")] static extern IntPtr DispatchMessage(ref MSG msg);
 [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr hwnd,uint attr,out int v,int size);
 [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access,bool inherit,uint pid);
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode)] static extern bool QueryFullProcessImageName(IntPtr h,uint flags,StringBuilder b,ref int n);
 [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
 static void CheckOutputParent(string path) {
  DirectoryInfo p=new DirectoryInfo(Path.GetDirectoryName(path));
  while(p!=null){if(!p.Exists||(p.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("Unsafe observer output parent");p=p.Parent;}
 }
 static FileStream OpenNew(string path){CheckOutputParent(path);return new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.Read);}
 static void WriteNewText(string path,string value){using(StreamWriter writer=new StreamWriter(OpenNew(path),new UTF8Encoding(false)))writer.Write(value);}
 static string J(string s){StringBuilder b=new StringBuilder("\"");foreach(char c in s){if(c=='"'||c=='\\'){b.Append('\\');b.Append(c);}else if(c<32){b.Append("\\u");b.Append(((int)c).ToString("x4"));}else b.Append(c);}return b.Append('"').ToString();}
 static string B(bool x){return x?"true":"false";}
 static string Time(){return DateTime.UtcNow.ToString("o");}
 static string ProcessImage(uint pid){IntPtr h=OpenProcess(0x1000,false,pid);if(h==IntPtr.Zero)return "";try{StringBuilder b=new StringBuilder(32768);int n=b.Capacity;return QueryFullProcessImageName(h,0,b,ref n)?b.ToString():"";}finally{CloseHandle(h);}}
 class Frame {public string File,Hash;public long Ms,CaptureMs;public int Width,Height;}
 class Session {
  readonly string target,dir;readonly int timeout,visibleSeconds;readonly Stopwatch clock=Stopwatch.StartNew();
  readonly List<Frame> frames=new List<Frame>();readonly HashSet<uint> pids=new HashSet<uint>();
  long firstVisible=-1,lastSample=-1,maxGap=0,bytes=0;int samples=0,errors=0,events=0,discarded=0;
  bool capped=false;string lastHash="",reason="timeout";StreamWriter log;EventProc callback;
  IntPtr showHook,foregroundHook;
  public Session(string t,string d,int seconds,int visible){target=t;dir=d;timeout=seconds;visibleSeconds=visible;}
  bool Owned(IntPtr h,out uint pid){
   pid=0;if(h==IntPtr.Zero||GetAncestor(h,GA_ROOT)!=h)return false;GetWindowThreadProcessId(h,out pid);
   if(pid==0)return false;
   if(!String.Equals(ProcessImage(pid),target,StringComparison.OrdinalIgnoreCase))return false;
   pids.Add(pid);return true;
  }
  bool RealVisible(IntPtr h){int cloak=0;return IsWindowVisible(h)&&!(DwmGetWindowAttribute(h,14,out cloak,4)==0&&cloak!=0);}
  void OnEvent(IntPtr hook,uint evt,IntPtr h,int obj,int child,uint thread,uint ms){
   if(obj!=0||child!=0)return;
   try{uint pid;if(!Owned(h,out pid))return;bool visible=RealVisible(h);if(visible&&firstVisible<0)firstVisible=clock.ElapsedMilliseconds;
    if(events>=1000){capped=true;return;}events++;
    StringBuilder cls=new StringBuilder(256);GetClassName(h,cls,cls.Capacity);
    log.WriteLine("{\"kind\":\"window-event\",\"utc\":"+J(Time())+",\"elapsed_ms\":"+clock.ElapsedMilliseconds+",\"event\":"+J(evt==SHOW?"show":evt==HIDE?"hide":"foreground")+",\"event_tick_ms\":"+ms+",\"pid\":"+pid+",\"hwnd\":"+J(h.ToInt64().ToString("X"))+",\"class\":"+J(cls.ToString())+",\"visible\":"+B(visible)+"}");
   }catch{errors++;}
  }
  void Capture(){
   IntPtr h=GetForegroundWindow();uint pid;
   if(!Owned(h,out pid)||!RealVisible(h))return;
   long at=clock.ElapsedMilliseconds;if(firstVisible<0)firstVisible=at;
   if(lastSample>=0)maxGap=Math.Max(maxGap,at-lastSample);lastSample=at;samples++;
   R r;if(!GetWindowRect(h,out r)){discarded++;return;}
   int w=r.Right-r.Left,height=r.Bottom-r.Top;int x=GetSystemMetrics(76),y=GetSystemMetrics(77),screenW=GetSystemMetrics(78),screenH=GetSystemMetrics(79);
   if(w<32||height<32||w>2048||height>1536||r.Left<x||r.Top<y||r.Right>x+screenW||r.Bottom>y+screenH){discarded++;return;}
   using(Bitmap image=new Bitmap(w,height,PixelFormat.Format32bppRgb)){
    using(Graphics g=Graphics.FromImage(image))g.CopyFromScreen(r.Left,r.Top,0,0,new Size(w,height),CopyPixelOperation.SourceCopy);
    uint afterPid;if(GetForegroundWindow()!=h||!Owned(h,out afterPid)||pid!=afterPid||!RealVisible(h)){discarded++;return;}
    using(MemoryStream m=new MemoryStream()){
     image.Save(m,ImageFormat.Png);byte[] data=m.ToArray();string hash;
     using(SHA256 sha=SHA256.Create())hash=BitConverter.ToString(sha.ComputeHash(data)).Replace("-","").ToLowerInvariant();
     if(hash==lastHash)return;
     if(frames.Count>=160||bytes+data.Length>64L*1024*1024){capped=true;return;}
     lastHash=hash;bytes+=data.Length;string name=String.Format("frame-{0:000}-{1}ms.png",frames.Count,at);
     using(FileStream stream=OpenNew(Path.Combine(dir,"frames",name)))stream.Write(data,0,data.Length);
     Frame f=new Frame{File=name,Hash=hash,Ms=at,CaptureMs=clock.ElapsedMilliseconds-at,Width=w,Height=height};frames.Add(f);
     log.WriteLine("{\"kind\":\"frame\",\"utc\":"+J(Time())+",\"elapsed_ms\":"+at+",\"capture_ms\":"+f.CaptureMs+",\"name\":"+J(name)+",\"sha256\":"+J(hash)+",\"width\":"+w+",\"height\":"+height+",\"pid\":"+pid+"}");
    }
   }
  }
  void ContactSheets(){
   const int tw=320,th=220,label=24,cols=3,rows=4;
   for(int page=0;page*cols*rows<frames.Count;page++){
    using(Bitmap sheet=new Bitmap(cols*tw,rows*(th+label),PixelFormat.Format32bppRgb))
    using(Graphics g=Graphics.FromImage(sheet))
    using(Font font=new Font("Segoe UI",10)){
     g.Clear(Color.White);
     for(int i=0;i<cols*rows&&page*cols*rows+i<frames.Count;i++){
      int j=page*cols*rows+i;Frame f=frames[j];int x=(i%cols)*tw,y=(i/cols)*(th+label);
      using(Image img=Image.FromFile(Path.Combine(dir,"frames",f.File))){
       float scale=Math.Min((float)tw/img.Width,(float)th/img.Height);int w=(int)(img.Width*scale),h=(int)(img.Height*scale);
       g.DrawImage(img,x+(tw-w)/2,y+(th-h)/2,w,h);
      }
      g.DrawString("#"+j+"  "+f.Ms+" ms   "+f.CaptureMs+" ms capture",font,Brushes.Black,x+5,y+th+3);
     }
     using(FileStream stream=OpenNew(Path.Combine(dir,String.Format("contact-{0:00}.png",page+1))))sheet.Save(stream,ImageFormat.Png);
    }
   }
  }
  public void Run(){
   string frameDir=Path.Combine(dir,"frames");CheckOutputParent(frameDir);
   if(Directory.Exists(frameDir)||File.Exists(frameDir))throw new IOException("Frame directory already exists");
   Directory.CreateDirectory(frameDir);CheckOutputParent(Path.Combine(frameDir,"placeholder"));bool hooks=false;
   using(log=new StreamWriter(OpenNew(Path.Combine(dir,"events.jsonl")),new UTF8Encoding(false))){
    log.AutoFlush=true;callback=OnEvent;
    try{
     showHook=SetWinEventHook(SHOW,HIDE,IntPtr.Zero,callback,0,0,0);foregroundHook=SetWinEventHook(FOREGROUND,FOREGROUND,IntPtr.Zero,callback,0,0,0);
     hooks=showHook!=IntPtr.Zero&&foregroundHook!=IntPtr.Zero;if(!hooks){reason="hook-failure";return;}
     WriteNewText(Path.Combine(dir,"ready.json"),"{\"utc\":"+J(Time())+",\"hooks\":true}");
     while(clock.Elapsed.TotalSeconds<timeout){
      MSG msg;while(PeekMessage(out msg,IntPtr.Zero,0,0,PM_REMOVE)){TranslateMessage(ref msg);DispatchMessage(ref msg);}
      if(pids.Count>1){reason="ambiguous-processes";break;}
      try{Capture();}catch{errors++;}
      if(File.Exists(Path.Combine(dir,"stop"))){reason="stop";break;}
      if(capped){reason="cap";break;}
      if(firstVisible>=0&&clock.ElapsedMilliseconds-firstVisible>=visibleSeconds*1000){reason="visible-interval-complete";break;}
      Thread.Sleep(12);
     }
    }finally{
     if(showHook!=IntPtr.Zero)UnhookWinEvent(showHook);if(foregroundHook!=IntPtr.Zero)UnhookWinEvent(foregroundHook);
     try{ContactSheets();}catch{errors++;}
     WriteNewText(Path.Combine(dir,"summary.json"),"{\"utc\":"+J(Time())+",\"ended\":"+J(reason)+",\"hooks\":"+B(hooks)+",\"first_visible_ms\":"+firstVisible+",\"process_count\":"+pids.Count+",\"window_events\":"+events+",\"foreground_samples\":"+samples+",\"changed_frames\":"+frames.Count+",\"max_sample_gap_ms\":"+maxGap+",\"discarded_samples\":"+discarded+",\"errors\":"+errors+",\"bounded_out\":"+B(capped)+",\"saved_png_bytes\":"+bytes+"}");
    }
   }
  }
 }
 public static void Run(string target,string dir,int timeout,int visibleSeconds){new Session(target,dir,timeout,visibleSeconds).Run();}
}
"@
[FirstRenderRecorder]::Run($target.FullName,$dir.FullName,$TimeoutSeconds,$VisibleSeconds)
