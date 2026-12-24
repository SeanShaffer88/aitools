using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text;
using Microsoft.Win32.SafeHandles;

// One exact owned fixture identity. Query-limited handle is kept for the
// lifetime of the observed instance; no process modification or generic input.
internal sealed class FixtureOwnedProcessIdentity : IDisposable
{
    private readonly SafeProcessHandle held;
    internal readonly int Pid;
    internal readonly long Creation;
    private static void Need(bool ok,string code){if(!ok)throw new InvalidDataException("fixture:"+code);}
    private static bool Same(string a,string b){return String.Equals(Path.GetFullPath(a).TrimEnd('\\'),Path.GetFullPath(b).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase);}
    [DllImport("kernel32.dll",SetLastError=true)]
    private static extern Microsoft.Win32.SafeHandles.SafeProcessHandle OpenProcess(uint access,bool inherit,int pid);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true,ExactSpelling=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool QueryFullProcessImageNameW(Microsoft.Win32.SafeHandles.SafeProcessHandle h,uint flags,StringBuilder text,ref uint size);

    [DllImport("advapi32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool OpenProcessToken(Microsoft.Win32.SafeHandles.SafeProcessHandle process,uint access,out IntPtr token);
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool CloseHandle(IntPtr token);

    [DllImport("advapi32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetTokenInformation(IntPtr token,int kind,IntPtr buffer,int length,out int actual);
    private static string ReadTokenUser(IntPtr token){
        int required;bool sized=GetTokenInformation(token,1,IntPtr.Zero,0,out required);int error=Marshal.GetLastWin32Error();
        Need(!sized&&error==122&&required>=IntPtr.Size+8&&required<=4096,"token-size");
        IntPtr memory=Marshal.AllocHGlobal(required);
        try{
            int actual;Need(GetTokenInformation(token,1,memory,required,out actual)&&actual>=IntPtr.Size+8&&actual<=required,"token-user");
            IntPtr sid=Marshal.ReadIntPtr(memory);long begin=memory.ToInt64(),end=checked(begin+actual),address=sid.ToInt64();
            Need(address>=begin&&address<=end-8&&(address&3)==0,"sid-buffer");
            int version=Marshal.ReadByte(sid,0),count=Marshal.ReadByte(sid,1),size=checked(8+count*4);
            Need(version==1&&count<=15&&address<=end-size,"sid-shape");
            var bytes=new byte[size];Marshal.Copy(sid,bytes,0,size);var parsed=new SecurityIdentifier(bytes,0);
            Need(parsed.BinaryLength==size,"sid-length");return parsed.Value;
        }finally{Marshal.FreeHGlobal(memory);}
    }
    [DllImport("kernel32.dll",SetLastError=true)]
    [return:MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetProcessTimes(Microsoft.Win32.SafeHandles.SafeProcessHandle process,out long created,out long exited,out long kernel,out long user);
    private static long NativeCreation(Microsoft.Win32.SafeHandles.SafeProcessHandle process){
        long created,exited,kernel,user;
        if(!GetProcessTimes(process,out created,out exited,out kernel,out user))throw new Win32Exception(Marshal.GetLastWin32Error());
        Need(created>0&&exited==0,"process-time");return created;
    }

    internal FixtureOwnedProcessIdentity(int pid,string expectedImage,string expectedSid,Action<string> mark)
    {
        Need(pid>0,"owned-pid");Pid=pid;
        mark("identity-open-limited");held=OpenProcess(0x1000,false,pid);
        if(held==null||held.IsInvalid){int code=Marshal.GetLastWin32Error();if(held!=null)held.Dispose();throw new Win32Exception(code);}
        try{
            mark("identity-path");var b=new StringBuilder(1024);uint len=1024;
            if(!QueryFullProcessImageNameW(held,0,b,ref len))throw new Win32Exception(Marshal.GetLastWin32Error());
            Need(len==(uint)b.Length&&len<1024&&Same(b.ToString(),expectedImage),"owned-image-path");
            mark("identity-token");IntPtr token;
            if(!OpenProcessToken(held,8,out token))throw new Win32Exception(Marshal.GetLastWin32Error());
            try{Need(ReadTokenUser(token)==expectedSid,"owned-user-sid");}finally{CloseHandle(token);}
            mark("identity-creation");Creation=NativeCreation(held);
        }catch{held.Dispose();throw;}
    }
    internal bool IsActive(){return NativeCreation(held)==Creation;}
    public void Dispose(){held.Dispose();}
}
