using System;
using System.IO;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Diagnostics;

public static class ToolboxWindowsCaps {
    const uint Suspended=4, UnicodeEnv=0x400, NoWindow=0x8000000;
    const uint JobMemory=0x200, KillClose=0x2000, ActiveLimit=8;
    [StructLayout(LayoutKind.Sequential)] struct Basic {
        public long processTime, jobTime;
        public uint flags;
        public UIntPtr min, max;
        public uint active;
        public UIntPtr affinity;
        public uint priority, scheduling;
    }
    [StructLayout(LayoutKind.Sequential)] struct IO {
        public ulong ro, wo, oo, rb, wb, ob;
    }
    [StructLayout(LayoutKind.Sequential)] struct Limits {
        public Basic basic;
        public IO io;
        public UIntPtr procMem, jobMem, peakProc, peakJob;
    }
    [StructLayout(LayoutKind.Sequential)] struct Cpu { public uint flags, rate; }
    [StructLayout(LayoutKind.Sequential)] struct Startup {
        public uint cb;
        public IntPtr reserved, desktop, title;
        public uint x,y,xsize,ysize,xchars,ychars,fill,flags;
        public ushort show,count;
        public IntPtr more,input,output,error;
    }
    [StructLayout(LayoutKind.Sequential)] struct ProcessInfo {
        public IntPtr process,thread;
        public uint pid,tid;
    }
    [DllImport("kernel32.dll",SetLastError=true)] static extern IntPtr CreateJobObjectW(IntPtr sa,IntPtr name);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool SetInformationJobObject(IntPtr job,int cls,IntPtr info,uint size);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool AssignProcessToJobObject(IntPtr job,IntPtr process);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateJobObject(IntPtr job,uint exit);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateProcess(IntPtr process,uint exit);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll",SetLastError=true)] static extern uint ResumeThread(IntPtr thread);
    [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr handle,uint ms);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetExitCodeProcess(IntPtr process,out uint exit);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)] static extern bool CreateProcessW(
        string file,StringBuilder command,IntPtr procSec,IntPtr threadSec,bool inherit,
        uint flags,IntPtr env,string cwd,ref Startup startup,out ProcessInfo info);
    static void Check(bool ok,string action) { if(!ok) throw new InvalidOperationException(action+" failed (Win32 "+Marshal.GetLastWin32Error()+")."); }
    static void Set<T>(IntPtr job,int cls,T value) {
        int bytes=Marshal.SizeOf<T>(); IntPtr p=Marshal.AllocHGlobal(bytes);
        try { Marshal.StructureToPtr(value,p,false); Check(SetInformationJobObject(job,cls,p,(uint)bytes),"Apply resource limit"); }
        finally { Marshal.FreeHGlobal(p); }
    }
    public sealed class Result {
        public string status {get;set;}
        public uint? child_exit_code {get;set;}
        public long elapsed_ms {get;set;}
    }
    public static Result Execute(string exe,string command,string cwd,string sha,int wall,int memory,int cpu,int count) {
        if(IntPtr.Size!=8) throw new PlatformNotSupportedException("Requires x64 PowerShell.");
        var watch=Stopwatch.StartNew();
        IntPtr job=IntPtr.Zero,env=IntPtr.Zero;
        var pi=new ProcessInfo();
        bool assigned=false;
        try {
            job=CreateJobObjectW(IntPtr.Zero,IntPtr.Zero);
            Check(job!=IntPtr.Zero,"Create Job Object");
            var limits=new Limits();
            limits.basic.flags=JobMemory|KillClose|ActiveLimit;
            limits.basic.active=(uint)count;
            limits.jobMem=(UIntPtr)((ulong)memory*1024*1024);
            Set(job,9,limits);
            Set(job,15,new Cpu{flags=5,rate=(uint)cpu*100});
            string windows=Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            env=Marshal.StringToHGlobalUni("SystemRoot="+windows+"\0WINDIR="+windows+"\0\0");
            var startup=new Startup{cb=(uint)Marshal.SizeOf<Startup>()};
            using(var file=new FileStream(exe,FileMode.Open,FileAccess.Read,FileShare.Read)) {
                if(file.Length>512L*1024*1024) throw new InvalidOperationException("Executable exceeds the pin verification limit.");
                string actual=Convert.ToHexString(SHA256.HashData(file));
                if(!String.Equals(actual,sha,StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Executable hash does not match.");
                Check(CreateProcessW(exe,new StringBuilder(command),IntPtr.Zero,IntPtr.Zero,false,
                    Suspended|UnicodeEnv|NoWindow,env,cwd,ref startup,out pi),"Create suspended process");
            }
            Check(AssignProcessToJobObject(job,pi.process),"Assign suspended process");
            assigned=true;
            Check(ResumeThread(pi.thread)==1,"Resume supervised process");
            uint waited=WaitForSingleObject(pi.process,(uint)wall*1000);
            if(waited==258) return new Result {status="timed_out",elapsed_ms=watch.ElapsedMilliseconds};
            Check(waited==0,"Wait for supervised process");
            uint exit;
            Check(GetExitCodeProcess(pi.process,out exit),"Read supervised process exit");
            return new Result {status=exit==0?"passed":"failed",child_exit_code=exit,elapsed_ms=watch.ElapsedMilliseconds};
        } finally {
            if(assigned) {
                // Close of the final non-inherited handle also kills members.
                TerminateJobObject(job,124);
            } else if(pi.process!=IntPtr.Zero) {
                TerminateProcess(pi.process,125);
            }
            if(job!=IntPtr.Zero) CloseHandle(job);
            if(pi.thread!=IntPtr.Zero) CloseHandle(pi.thread);
            if(pi.process!=IntPtr.Zero) CloseHandle(pi.process);
            if(env!=IntPtr.Zero) Marshal.FreeHGlobal(env);
        }
    }
}
