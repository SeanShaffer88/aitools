#nullable enable
using System;
using System.IO;
using Microsoft.Win32.SafeHandles;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;

// Only a retained handle obtained from our own Process.Start, never OpenProcess by PID.
internal static class ProcessIdentity
{
    internal enum Status { NotLaunched, Verified, Exited, PidUnavailable, PidMismatch, TimeUnavailable, TimeMismatch, PathUnavailable, PathMismatch, ExitQueryUnavailable, ExitStateMismatch, WaitUnavailable, HashUnavailable, HashMismatch }
    internal readonly record struct Proof(Status State,uint Pid,long CreationTicks,int Error);
    [StructLayout(LayoutKind.Sequential)] struct Ft { public uint Low,High; public long Value=>unchecked((long)(((ulong)High<<32)|Low)); }
    [DllImport("kernel32.dll",SetLastError=true)] static extern uint GetProcessId(SafeProcessHandle h);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetProcessTimes(SafeProcessHandle h,out Ft c,out Ft e,out Ft k,out Ft u);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetExitCodeProcess(SafeProcessHandle h,out uint code);
    [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(SafeProcessHandle h,uint ms);
    [DllImport("kernel32.dll",EntryPoint="QueryFullProcessImageNameW",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)]
    static extern bool QueryFullProcessImageName(SafeProcessHandle h,uint flags,StringBuilder path,ref uint count);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool TerminateProcess(SafeProcessHandle h,uint exitCode);
    internal static Status WaitState(uint result)=>result==0?Status.Exited:result==258?Status.Verified:Status.WaitUnavailable;
    internal static bool ConfirmedExited(SafeProcessHandle h)=>WaitState(WaitForSingleObject(h,0))==Status.Exited;
    // Only the exact original launched handle, checked against its original PID.
    internal static bool StopLaunched(SafeProcessHandle h,uint expectedPid)
        => expectedPid!=0&&GetProcessId(h)==expectedPid&&(ConfirmedExited(h)||TerminateProcess(h,0x5151));
    internal static bool MayWait(Status state)=>state is Status.PidUnavailable or Status.TimeUnavailable or Status.PathUnavailable or Status.ExitQueryUnavailable or Status.WaitUnavailable or Status.HashUnavailable;
    internal static Proof Read(SafeProcessHandle h,uint expectedPid,long expectedCreation,long notBefore,string exactPath,string? expectedSha,int expectedBytes)
    {
        var pid=GetProcessId(h); if(pid==0)return new(Status.PidUnavailable,0,0,Marshal.GetLastWin32Error());
        if(pid!=expectedPid)return new(Status.PidMismatch,pid,0,0);
        uint wait=WaitForSingleObject(h,0);
        if(WaitState(wait)==Status.Exited)return new(Status.Exited,pid,0,0);
        if(WaitState(wait)!=Status.Verified)return new(Status.WaitUnavailable,pid,0,Marshal.GetLastWin32Error());
        if(!GetExitCodeProcess(h,out uint code))return new(Status.ExitQueryUnavailable,pid,0,Marshal.GetLastWin32Error());
        if(code!=259)return new(ConfirmedExited(h)?Status.Exited:Status.ExitStateMismatch,pid,0,0);
        if(!GetProcessTimes(h,out Ft c,out _,out _,out _))return new(Status.TimeUnavailable,pid,0,Marshal.GetLastWin32Error());
        long ticks;
        try{ticks=DateTime.FromFileTimeUtc(c.Value).Ticks;}catch(ArgumentOutOfRangeException){return new(Status.TimeMismatch,pid,0,0);}
        if(ticks<notBefore||ticks>DateTime.UtcNow.Ticks||expectedCreation!=0&&ticks!=expectedCreation)return new(Status.TimeMismatch,pid,ticks,0);
        var b=new StringBuilder(32768);uint n=(uint)b.Capacity;
        if(!QueryFullProcessImageName(h,0,b,ref n))return new(Status.PathUnavailable,pid,ticks,Marshal.GetLastWin32Error());
        if(n==0||n>=32768||!String.Equals(b.ToString(),exactPath,StringComparison.OrdinalIgnoreCase))return new(Status.PathMismatch,pid,ticks,0);
        if(expectedSha is not null){
            try{
                if(expectedBytes<=0||expectedBytes>10*1024*1024)return new(Status.HashMismatch,pid,ticks,0);
                using var f=new FileStream(exactPath,FileMode.Open,FileAccess.Read,FileShare.Read);
                if(f.Length!=expectedBytes)return new(Status.HashMismatch,pid,ticks,0);
                var bytes=new byte[expectedBytes];f.ReadExactly(bytes);
                if(f.ReadByte()!=-1||!String.Equals(Convert.ToHexString(SHA256.HashData(bytes)),expectedSha,StringComparison.OrdinalIgnoreCase))return new(Status.HashMismatch,pid,ticks,0);
            }catch(IOException){return new(Status.HashUnavailable,pid,ticks,0);}
             catch(UnauthorizedAccessException){return new(Status.HashUnavailable,pid,ticks,0);}
        }
        uint finalWait=WaitForSingleObject(h,0);
        if(WaitState(finalWait)==Status.Exited)return new(Status.Exited,pid,ticks,0);
        if(WaitState(finalWait)!=Status.Verified)return new(Status.WaitUnavailable,pid,ticks,Marshal.GetLastWin32Error());
        return new(Status.Verified,pid,ticks,0);
    }
}
