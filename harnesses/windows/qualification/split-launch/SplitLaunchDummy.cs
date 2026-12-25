using System;
using System.Runtime.InteropServices;
using System.Threading;
using System.Globalization;

// Harmless fixed dummy: message-only HWND, never visible; no input,
// filesystem writes, networking or user-profile access. Natural short exit.
internal static class SplitLaunchDummy {
    [DllImport("user32.dll",CharSet=CharSet.Unicode,SetLastError=true,ExactSpelling=true)]
    static extern IntPtr CreateWindowExW(uint ex,string klass,string title,uint style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr instance,IntPtr parameter);
    [DllImport("user32.dll")] static extern bool DestroyWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    static int Main(string[] args){
        if(args.Length!=0)return 2;
        IntPtr hwnd=CreateWindowExW(0,"Static","",0,0,0,0,0,new IntPtr(-3),IntPtr.Zero,IntPtr.Zero,IntPtr.Zero);
        if(hwnd==IntPtr.Zero)return 3;
        try{
            if(IsWindowVisible(hwnd))return 4;
            Console.WriteLine("DUMMY_HWND="+hwnd.ToInt64().ToString("X",CultureInfo.InvariantCulture));
            Console.Out.Flush();Thread.Sleep(5000);return 0;
        } finally {DestroyWindow(hwnd);}
    }
}
