[CmdletBinding(DefaultParameterSetName='Measure')]
param(
 [Parameter(Mandatory,ParameterSetName='Measure')][ValidateRange(1,2147483647)][int]$ProcessId,
 [Parameter(Mandatory,ParameterSetName='Measure')][ValidateRange(2,100000)][int]$ExpectedRows,
 [Parameter(ParameterSetName='Measure')][ValidateRange(20,100)][int]$Samples=20,
 [Parameter(ParameterSetName='Measure')][ValidateRange(10,5000)][int]$MaxP95Ms=50,
 [Parameter(ParameterSetName='Measure')][ValidateRange(80,640)][int]$RegionWidth=300,
 [Parameter(ParameterSetName='Measure')][ValidateRange(8,64)][int]$RegionHeight=15,
 [Parameter(Mandatory,ParameterSetName='Measure')][switch]$UseDisposableDesktop,
 [Parameter(Mandatory,ParameterSetName='SelfTest')][switch]$SelfTest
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
if($PSVersionTable.PSEdition -ne 'Desktop' -or !$UseDisposableDesktop -or ![Environment]::UserInteractive){throw 'Use Windows PowerShell 5.1 in a disposable interactive desktop.'}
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
 public static double[] Measure(IntPtr window,IntPtr list,int expected,int count,int width,int height){
  if(ReadMessage(list,4100)!=expected)throw new InvalidOperationException("Unexpected visible row count.");
  var header=new IntPtr(ReadMessage(list,4127));
  Rect h,l;
  if(header==IntPtr.Zero||!GetWindowRect(header,out h)||!GetWindowRect(list,out l)
     ||h.L+width+3>l.R||h.B+height+3>l.B)throw new InvalidOperationException("Invalid list paint region.");
  var click=new Point { X=h.L+35, Y=(h.T+h.B)/2 };
  var rowPoint=new Point { X=h.L+3, Y=h.B+3 };
  var rowFar=new Point { X=rowPoint.X+width-1, Y=rowPoint.Y+height-1 };
  Action guard=delegate {
   if(GetForegroundWindow()!=window||WindowFromPoint(click)!=header||
      WindowFromPoint(rowPoint)!=list||WindowFromPoint(rowFar)!=list)
    throw new InvalidOperationException("The target header or first-row region is not exposed in the foreground.");
  };
  guard();
  var values=new double[count];
  using(var bmp=new Bitmap(width,height,PixelFormat.Format24bppRgb))
  using(var g=Graphics.FromImage(bmp)){
   var buffer=new byte[((width*3+3)&~3)*height];
   Func<uint> frame=delegate {
    g.CopyFromScreen(rowPoint.X,rowPoint.Y,0,0,new Size(width,height));
    var b=bmp.LockBits(new Rectangle(0,0,width,height),ImageLockMode.ReadOnly,PixelFormat.Format24bppRgb);
    try{
     Marshal.Copy(b.Scan0,buffer,0,buffer.Length);
     uint hash=2166136261;
     unchecked { for(int y=0;y<height;y++)for(int x=0;x<width*3;x++)hash=(hash^buffer[y*b.Stride+x])*16777619; }
     return hash;
    } finally {bmp.UnlockBits(b);}
   };
   var watch=new Stopwatch();
   uint a=frame(),bhash=0,before=a;
   for(int i=0;i<count;i++){
    guard();
    if(frame()!=before)throw new InvalidOperationException("The first-row region changed before input.");
    if(!SetCursorPos(click.X,click.Y))throw new InvalidOperationException("Cannot move the test cursor.");
    guard();
    watch.Restart();
    mouse_event(2,0,0,0,UIntPtr.Zero);mouse_event(4,0,0,0,UIntPtr.Zero);
    uint value;
    while((value=frame())==before){
     if(watch.ElapsedMilliseconds>1500)throw new InvalidOperationException("No observed paint change after sort click.");
     Thread.Sleep(1);
    }
    values[i]=watch.Elapsed.TotalMilliseconds;
    if(i==0)bhash=value;
    uint wanted=i%2==0?bhash:a;
    Thread.Sleep(Math.Max(550,GetDoubleClickTime()+30));
    guard();
    if(value!=wanted||frame()!=wanted||ReadMessage(list,4100)!=expected)
     throw new InvalidOperationException("Reversing the column sort did not restore the expected visible state.");
    before=wanted;
   }
  }
  return values;
 }
}
'@
[void][ListSortPaintProbe]::SetProcessDpiAwarenessContext([IntPtr](-4))
$p=Get-Process -Id $ProcessId
$win=$p.MainWindowHandle
$list=[ListSortPaintProbe]::FindList($win)
if($win -eq [IntPtr]::Zero -or $list -eq [IntPtr]::Zero){throw 'Target has no direct native list.'}
$times=[ListSortPaintProbe]::Measure($win,$list,$ExpectedRows,$Samples,$RegionWidth,$RegionHeight)
$p95=Percentile $times .95
[pscustomobject]@{
 method='header click to first changed, stable painted row with alternating reversal';
 rows=$ExpectedRows; dpi=[ListSortPaintProbe]::GetDpiForWindow($win);
 samples=$Samples; p50_ms=(Percentile $times .5); p95_ms=$p95;
 max_p95_ms=$MaxP95Ms; pass=($p95-le$MaxP95Ms)
}
