using System;
using System.Collections.Generic;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Threading;

static class DisplayInventory {
 [StructLayout(LayoutKind.Sequential)] struct Box {
  public int L,T,R,B;
  public override string ToString(){return String.Format("{0},{1}-{2},{3}",L,T,R,B);}
 }
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)] struct MON {
  public uint Size; public Box Area, Work; public uint Flags;
  [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string Device;
 }
 delegate bool MonitorProc(IntPtr handle,IntPtr dc,IntPtr box,IntPtr data);
 [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
 [DllImport("user32.dll")] static extern bool EnumDisplayMonitors(IntPtr dc,IntPtr clip,MonitorProc cb,IntPtr data);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool GetMonitorInfo(IntPtr handle,ref MON info);
 [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr h,uint flags);
 [DllImport("user32.dll")] static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
 [DllImport("user32.dll")] static extern IntPtr GetThreadDpiAwarenessContext();
 [DllImport("user32.dll")] static extern IntPtr GetWindowDpiAwarenessContext(IntPtr hwnd);
 [DllImport("user32.dll")] static extern bool AreDpiAwarenessContextsEqual(IntPtr first,IntPtr second);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr module,IntPtr data);
 [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h,out Box rect);
 static readonly IntPtr Pmv2=new IntPtr(-4);
 const int MaxDisplays=64, MaxSamples=20, SampleDelayMs=100;
 sealed class Display {
  public IntPtr Handle; public MON Info; public uint Dpi;
 }
 static bool Positive(Box b){return b.L<b.R&&b.T<b.B;}
 static bool Contains(Box outer,Box inner){
  return Positive(inner)&&outer.L<=inner.L&&outer.R>=inner.R&&outer.T<=inner.T&&outer.B>=inner.B;
 }
 static bool SameBox(Box a,Box b){return a.L==b.L&&a.T==b.T&&a.R==b.R&&a.B==b.B;}
 static bool Disjoint(Box a,Box b){return a.R<=b.L||b.R<=a.L||a.B<=b.T||b.B<=a.T;}
 static bool ValidGeometry(MON m){return Positive(m.Area)&&Contains(m.Area,m.Work);}
 static void Need(bool ok,string reason){if(!ok)throw new InvalidOperationException(reason);}
 static Dictionary<string,Display> Validate(List<Display> all){
  Need(all.Count>0&&all.Count<=MaxDisplays,"Empty or oversized monitor inventory");
  var byDevice=new Dictionary<string,Display>(StringComparer.OrdinalIgnoreCase);
  var handles=new HashSet<IntPtr>();
  int primary=0;
  foreach(var d in all){
   Need(d.Handle!=IntPtr.Zero&&handles.Add(d.Handle),"Invalid or duplicate monitor handle");
   Need(!String.IsNullOrWhiteSpace(d.Info.Device)&&!byDevice.ContainsKey(d.Info.Device),"Invalid or duplicate monitor name");
   Need(ValidGeometry(d.Info)&&d.Dpi>0,"Invalid monitor geometry or effective DPI");
   if((d.Info.Flags&1)!=0)primary++;
   byDevice.Add(d.Info.Device,d);
  }
  Need(primary==1,"Expected exactly one primary monitor");
  return byDevice;
 }
 static bool Stable(List<Display> baseline,List<Display> current){
  var a=Validate(baseline);var b=Validate(current);
  if(a.Count!=b.Count)return false;
  foreach(var pair in a){
   Display d;
   if(!b.TryGetValue(pair.Key,out d))return false;
   var old=pair.Value;
   if(old.Handle!=d.Handle||old.Dpi!=d.Dpi||old.Info.Flags!=d.Info.Flags||
      !SameBox(old.Info.Area,d.Info.Area)||!SameBox(old.Info.Work,d.Info.Work))return false;
  }
  return true;
 }
 static bool Mixed(List<Display> all){
  Validate(all);
  for(int i=0;i<all.Count;i++)for(int j=i+1;j<all.Count;j++)
   if(all[i].Dpi!=all[j].Dpi&&Disjoint(all[i].Info.Area,all[j].Info.Area))return true;
  return false;
 }
 static List<Display> Displays(){
  var all=new List<Display>();
  Exception failure=null;
  bool complete=EnumDisplayMonitors(IntPtr.Zero,IntPtr.Zero,(handle,dc,rect,data)=>{
   try {
    Need(all.Count<MaxDisplays,"Too many monitors");
    var m=new MON{Size=(uint)Marshal.SizeOf(typeof(MON))};
    Need(GetMonitorInfo(handle,ref m)&&ValidGeometry(m),"Cannot read valid monitor geometry");
    // Use a one-pixel, hidden popup entirely inside the reported work area.
    var h=CreateWindowEx(0,"STATIC","Owned synthetic DPI reader",0x80000000,m.Work.L,m.Work.T,1,1,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);
    Need(h!=IntPtr.Zero,"Cannot create hidden DPI reader");
    uint dpi=0;
    try{
     Box actual;
     Need(!IsWindowVisible(h)&&GetWindowRect(h,out actual)&&Contains(m.Work,actual),"Hidden sample not inside monitor work area");
     Need(MonitorFromWindow(h,0)==handle&&AreDpiAwarenessContextsEqual(GetWindowDpiAwarenessContext(h),Pmv2),"Hidden sample not on expected monitor in per-monitor v2");
     dpi=GetDpiForWindow(h);
     Need(dpi>0,"Cannot measure effective DPI");
    }finally{Need(DestroyWindow(h),"Cannot remove owned hidden sample");}
    all.Add(new Display{Handle=handle,Info=m,Dpi=dpi});
    return true;
   }catch(Exception e){failure=e;return false;}
  },IntPtr.Zero);
  if(failure!=null)throw new InvalidOperationException("Monitor sample failed: "+failure.Message,failure);
  Need(complete,"Windows monitor enumeration failed");
  Validate(all);
  return all;
 }
 sealed class Options {
  public bool Mixed, Help, SelfTest;
  public int Samples=1;
 }
 static Options Parse(string[] args){
  var o=new Options();
  if(args.Length==1&&args[0]=="--help"){o.Help=true;return o;}
  if(args.Length==1&&args[0]=="--self-test"){o.SelfTest=true;return o;}
  bool hasSamples=false;
  for(int i=0;i<args.Length;i++){
   if(args[i]=="--require-mixed"&&!o.Mixed)o.Mixed=true;
   else if(args[i]=="--stable-samples"&&!hasSamples&&i+1<args.Length){
    hasSamples=true;
    if(!Int32.TryParse(args[++i],NumberStyles.None,CultureInfo.InvariantCulture,out o.Samples)||o.Samples<2||o.Samples>MaxSamples)return null;
   }else return null;
  }
  return o;
 }
 static void Print(List<Display> all){
  foreach(var d in all)Console.WriteLine("Monitor {0} area {1} work {2} measured DPI {3}",d.Info.Device,d.Info.Area,d.Info.Work,d.Dpi);
 }
 // Synthetic cases exercise the same comparison and option parsing used by Main.
 static Box Rect(int l,int t,int r,int b){return new Box{L=l,T=t,R=r,B=b};}
 static Display Synthetic(int id,string name,uint dpi,Box area,Box work,uint flags){
  return new Display{Handle=new IntPtr(id),Dpi=dpi,Info=new MON{Device=name,Area=area,Work=work,Flags=flags}};
 }
 static List<Display> Pair(){
  return new List<Display>{
   Synthetic(1,"synthetic-A",96,Rect(-100,0,0,100),Rect(-100,0,0,90),1),
   Synthetic(2,"synthetic-B",144,Rect(0,0,100,100),Rect(0,0,100,90),0)};
 }
 static void Assert(bool ok,string name,ref int count){Need(ok,"Synthetic test failed: "+name);count++;}
 static bool Rejected(List<Display> all){try{Validate(all);return false;}catch(InvalidOperationException){return true;}}
 static int SelfTest(){
  int n=0;
  var a=Pair();var b=Pair();b.Reverse();
  Assert(Stable(a,b),"order independent",ref n);
  Assert(Mixed(a),"mixed DPI",ref n);
  b=Pair();b[1].Dpi=96;Assert(!Stable(a,b)&&!Mixed(b),"changed and uniform DPI",ref n);
  b=Pair();b[1].Info.Work=Rect(0,0,100,80);Assert(!Stable(a,b),"changed work area",ref n);
  b=Pair();b[1].Info.Area=Rect(0,0,110,100);Assert(!Stable(a,b),"changed full area",ref n);
  b=Pair();b.RemoveAt(1);Assert(!Stable(a,b)&&!Mixed(b),"removed monitor",ref n);
  b=Pair();b[1].Info.Device="synthetic-C";Assert(!Stable(a,b),"changed device",ref n);
  b=Pair();b[1].Handle=new IntPtr(3);Assert(!Stable(a,b),"changed handle",ref n);
  b=Pair();b[0].Info.Flags=0;b[1].Info.Flags=1;Assert(!Stable(a,b),"changed primary",ref n);
  b=Pair();b[1].Info.Device="SYNTHETIC-A";Assert(Rejected(b),"duplicate device",ref n);
  b=Pair();b[1].Handle=b[0].Handle;Assert(Rejected(b),"duplicate handle",ref n);
  b=Pair();b[1].Info.Work=Rect(-1,0,100,90);Assert(Rejected(b),"work outside area",ref n);
  b=Pair();b[1].Info.Work=Rect(0,0,0,90);Assert(Rejected(b),"empty work",ref n);
  b=Pair();b[1].Dpi=0;Assert(Rejected(b),"unmeasured DPI",ref n);
  b=Pair();b[1].Info.Flags=1;Assert(Rejected(b),"multiple primaries",ref n);
  b=Pair();b[0].Info.Flags=0;Assert(Rejected(b),"missing primary",ref n);
  b=Pair();b[1].Info.Area=Rect(-50,0,100,100);Assert(!Mixed(b),"overlap is not extended",ref n);
  Assert(Rejected(new List<Display>()),"empty inventory",ref n);
  Assert(Parse(new string[0]).Samples==1&&Parse(new[]{"--require-mixed"}).Mixed,"old arguments",ref n);
  Assert(Parse(new[]{"--stable-samples","20","--require-mixed"}).Samples==20&&Parse(new[]{"--require-mixed","--stable-samples","2"}).Mixed,"combined options",ref n);
  foreach(var invalid in new[]{new[]{"--stable-samples"},new[]{"--stable-samples","1"},new[]{"--stable-samples","21"},new[]{"--stable-samples","-2"},new[]{"--stable-samples","+2"},new[]{"--stable-samples","2","--stable-samples","3"},new[]{"--require-mixed","--require-mixed"},new[]{"--self-test","--require-mixed"},new[]{"--unknown"}})
   Assert(Parse(invalid)==null,"invalid arguments",ref n);
  Console.WriteLine("{0} synthetic checks passed; no Win32 calls.",n);
  return 0;
 }
 static int Main(string[] args){
  var options=Parse(args);
  if(options==null)return 2;
  if(options.Help){Console.WriteLine("DisplayInventory.exe [--require-mixed] [--stable-samples 2..20] | --self-test");return 0;}
  try{
   if(options.SelfTest)return SelfTest();
   if(!Environment.Is64BitProcess||Environment.OSVersion.Platform!=PlatformID.Win32NT)return 2;
   var prior=SetThreadDpiAwarenessContext(Pmv2);
   Need(prior!=IntPtr.Zero,"Cannot set per-monitor v2 on the probe thread");
   try{
    Need(AreDpiAwarenessContextsEqual(GetThreadDpiAwarenessContext(),Pmv2),"Probe thread is not per-monitor v2");
    var baseline=Displays();
    Print(baseline);
    for(int i=1;i<options.Samples;i++){
     Thread.Sleep(SampleDelayMs);
     Need(Stable(baseline,Displays()),"Monitor inventory changed between samples; no stable-bench claim");
    }
    if(options.Samples>1)Console.WriteLine("Monitor inventory matched across {0} samples (100 ms delay between samples).",options.Samples);
    if(!options.Mixed)return 0;
    if(Mixed(baseline)){Console.WriteLine("Mixed DPI prerequisite met. No product window was tested.");return 0;}
    Console.Error.WriteLine("No two extended monitors with different measured DPI.");
    return 1;
   }finally{Need(SetThreadDpiAwarenessContext(prior)!=IntPtr.Zero,"Cannot restore probe thread DPI context");}
  }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
 }
}
