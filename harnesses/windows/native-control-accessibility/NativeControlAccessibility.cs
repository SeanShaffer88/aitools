using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Automation;
using System.Windows.Forms;
using Accessibility;

// Query only explicitly selected controls, never application field values.
class NativeControlAccessibility {
    [DllImport("user32")] static extern IntPtr GetDlgItem(IntPtr parent, int id);
    [DllImport("user32")] static extern int GetDlgCtrlID(IntPtr hwnd);
    [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr hwnd, uint obj, ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out IAccessible acc);
    static string Name(string value) { return (value ?? "").Replace("\r", " ").Replace("\n", " "); }
    static bool Check(IntPtr h, string uiaName, string role, string msaaName, int msaaRole) {
        var el = AutomationElement.FromHandle(h);
        string un = el.Current.Name, ur = el.Current.ControlType.ProgrammaticName;
        IAccessible a = null; Guid g = typeof(IAccessible).GUID;
        int hr = AccessibleObjectFromWindow(h, unchecked((uint)-4), ref g, out a);
        if (hr < 0 || a == null) throw new Exception("Native MSAA provider unavailable: " + hr);
        try {
            string mn = a.get_accName(0);
            int mr = Convert.ToInt32(a.get_accRole(0));
            bool ok = un == uiaName && ur == "ControlType." + role && mn == msaaName && mr == msaaRole;
            Console.WriteLine("{0} id={1} UIA {2} [{3}] MSAA {4} [{5}]",ok?"PASS":"FAIL",GetDlgCtrlID(h),ur,Name(un),mr,Name(mn));
            return ok;
        } finally { Marshal.ReleaseComObject(a); }
    }
    static int Fixture() {
        using(var f = new Form {Text="Synthetic accessibility fixture",Width=380,Height=150}) {
            var label=new Label{Text="Fixture name",Left=12,Top=15,AutoSize=true};
            var edit=new TextBox{Left=130,Top=10,Width=180,Text="Synthetic",AccessibleName="Fixture name"};
            var button=new Button{Text="Fixture button",Left=130,Top=50,Width=150};
            f.Controls.Add(label);f.Controls.Add(edit);f.Controls.Add(button);
            f.Shown += delegate { Console.WriteLine(GetDlgCtrlID(edit.Handle)+" "+GetDlgCtrlID(button.Handle)); Console.Out.Flush(); };
            Application.Run(f);
        } return 0;
    }
    static int SelfTest() {
        using (var p=Process.Start(new ProcessStartInfo{FileName=System.Reflection.Assembly.GetExecutingAssembly().Location,Arguments="--fixture",UseShellExecute=false,RedirectStandardOutput=true})) {
            try {
                var task=p.StandardOutput.ReadLineAsync();
                if(!task.Wait(5000) || String.IsNullOrWhiteSpace(task.Result)) throw new Exception("Fixture not ready");
                string[] ids=task.Result.Split(' ');
                for(int i=0;i<50;i++){p.Refresh();if(p.MainWindowHandle!=IntPtr.Zero)break;Thread.Sleep(100);}
                int e=int.Parse(ids[0]), b=int.Parse(ids[1]);
                IntPtr eh=GetDlgItem(p.MainWindowHandle,e),bh=GetDlgItem(p.MainWindowHandle,b);
                bool pass=Check(eh,"Fixture name","Edit","Fixture name",42) &&
                    Check(bh,"Fixture button","Button","Fixture button",43);
                bool rejects=!Check(bh,"Wrong name","Button","Wrong name",43);
                return pass&&rejects?0:1;
            } finally { if(!p.HasExited){p.CloseMainWindow();if(!p.WaitForExit(3000))p.Kill();} }
        }
    }
    [STAThread] static int Main(string[] args) {
        try {
            if(args.Length==1&&args[0]=="--self-test") return SelfTest();
            if(args.Length==1&&args[0]=="--fixture") return Fixture();
            if(args.Length!=6) { Console.Error.WriteLine("Usage: NativeControlAccessibility.exe PID CONTROL_ID UIA_NAME UIA_ROLE MSAA_NAME MSAA_ROLE");return 2; }
            int pid=int.Parse(args[0]), id=int.Parse(args[1]), mr=int.Parse(args[5]);
            if(pid<=0||id<=0||mr<=0||args[2].Length>512||args[4].Length>512)return 2;
            using(var process=Process.GetProcessById(pid)) {
                IntPtr hwnd=process.MainWindowHandle, child=GetDlgItem(hwnd,id);
                uint actual; GetWindowThreadProcessId(child,out actual);
                if(hwnd==IntPtr.Zero||child==IntPtr.Zero||actual!=(uint)pid)throw new Exception("Selected process/control not found");
                return Check(child,args[2],args[3],args[4],mr)?0:1;
            }
        } catch(Exception e) { Console.Error.WriteLine(e.GetType().Name+": "+e.Message);return 1; }
    }
}
