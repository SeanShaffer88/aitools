using System;
using System.Collections.Generic;

using System.Runtime.InteropServices;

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
 [DllImport("user32.dll")] static extern IntPtr GetWindowDpiAwarenessContext(IntPtr hwnd);
 [DllImport("user32.dll")] static extern int GetAwarenessFromDpiAwarenessContext(IntPtr context);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr CreateWindowEx(uint ex,string cls,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr module,IntPtr data);
 [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr h);
 sealed class Display {
  public IntPtr Handle; public MON Info; public uint Dpi;
 }
 static List<Display> Displays(){
  var all=new List<Display>();
  if(!EnumDisplayMonitors(IntPtr.Zero,IntPtr.Zero,(handle,dc,rect,data)=>{
    var m=new MON{Size=(uint)Marshal.SizeOf(typeof(MON))};
    if(!GetMonitorInfo(handle,ref m))return false;
    var h=CreateWindowEx(0,"STATIC","Owned synthetic DPI reader",0x80000000,m.Work.L+16,m.Work.T+16,32,32,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);
    uint dpi=0;
    if(h!=IntPtr.Zero){
     try{if(MonitorFromWindow(h,0)==handle&&GetAwarenessFromDpiAwarenessContext(GetWindowDpiAwarenessContext(h))==2)dpi=GetDpiForWindow(h);}finally{DestroyWindow(h);}
    }
    Console.WriteLine("Monitor {0} area {1} work {2} measured DPI {3}",m.Device,m.Area,m.Work,dpi);
    all.Add(new Display{Handle=handle,Info=m,Dpi=dpi}); return true;
  },IntPtr.Zero))throw new Exception("Windows monitor enumeration failed");
  return all;
 }
 static int Main(string[] args){
  if(args.Length==1&&args[0]=="--help"){Console.WriteLine("DisplayInventory.exe [--require-mixed]");return 0;}
  bool require=args.Length==1&&args[0]=="--require-mixed";
  if(args.Length>0&&!require)return 2;
  if(!Environment.Is64BitProcess||Environment.OSVersion.Platform!=PlatformID.Win32NT)return 2;
  try {
   var prior=SetThreadDpiAwarenessContext(new IntPtr(-4));
   if(prior==IntPtr.Zero)throw new InvalidOperationException("Cannot set per-monitor v2 on the probe thread");
   try {
    var all=Displays();
    if(all.Count==0||all.Exists(d=>d.Dpi==0))throw new InvalidOperationException("One or more monitors could not be measured");
    if(!require)return 0;
    for(int i=0;i<all.Count;i++)for(int j=i+1;j<all.Count;j++){
     var a=all[i];var b=all[j];var m=a.Info.Area;var n=b.Info.Area;
     if(a.Dpi!=b.Dpi&&(m.R<=n.L||n.R<=m.L||m.B<=n.T||n.B<=m.T)){
      Console.WriteLine("Mixed DPI prerequisite met. No product window was tested.");
      return 0;
     }
    }
    Console.Error.WriteLine("No two extended monitors with different measured DPI.");
    return 1;
   } finally {SetThreadDpiAwarenessContext(prior);}
  } catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
 }
}
