using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Globalization;
using System.Threading.Tasks;

// Fixed dummy-only executable. No arbitrary path/command input. Only the two
// exact child binaries beside this program are launched, each once, hidden.
// Retain the actual returned Process handle; no lookup or read of unrelated PIDs.
internal static class SplitLaunchNativeTest {
    static int checks;
    sealed class NativeFailure : Exception {
        internal readonly string Code;
        internal NativeFailure(string code){Code=code;}
    }
    [DllImport("kernel32.dll",SetLastError=true)] static extern uint GetProcessId(IntPtr process);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool GetProcessTimes(IntPtr process,out long created,out long exited,out long kernel,out long user);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true,ExactSpelling=true)]
    static extern bool QueryFullProcessImageNameW(IntPtr process,uint flags,StringBuilder path,ref uint size);
    [DllImport("kernel32.dll",SetLastError=true)] static extern uint WaitForSingleObject(IntPtr process,uint timeout);
    [DllImport("kernel32.dll",SetLastError=true)] static extern bool ProcessIdToSessionId(uint pid,out uint session);
    [DllImport("user32.dll",SetLastError=true)] static extern uint GetWindowThreadProcessId(IntPtr hwnd,out uint pid);
    [DllImport("user32.dll",CharSet=CharSet.Unicode,ExactSpelling=true,SetLastError=true)]
    static extern int GetClassNameW(IntPtr hwnd,StringBuilder name,int max);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool IsWindow(IntPtr hwnd);
    static void Check(bool value,string code) {
        if(!value)throw new NativeFailure(code);checks++;
    }
    static NativeFailure Win32(string code){return new NativeFailure(code+"_"+Marshal.GetLastWin32Error().ToString(CultureInfo.InvariantCulture));}
    static string Hash(string file){
        if((File.GetAttributes(file)&(FileAttributes.ReparsePoint|FileAttributes.Directory))!=0)throw new NativeFailure("DUMMY_PATH_TYPE");
        using(var input=new FileStream(file,FileMode.Open,FileAccess.Read,FileShare.Read))
        using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(input)).Replace("-","");
    }
    static string DummyPath(string name,string sha){
        string root=Path.GetFullPath(AppDomain.CurrentDomain.BaseDirectory);
        string path=Path.GetFullPath(Path.Combine(root,name));
        if(!String.Equals(Path.GetDirectoryName(path),root.TrimEnd(Path.DirectorySeparatorChar),StringComparison.OrdinalIgnoreCase))
            throw new NativeFailure("DUMMY_PATH_SCOPE");
        for(string dir=Path.GetDirectoryName(path);!String.IsNullOrEmpty(dir);dir=Path.GetDirectoryName(dir)){
            if((File.GetAttributes(dir)&(FileAttributes.ReparsePoint|FileAttributes.Directory))!=FileAttributes.Directory)
                throw new NativeFailure("DUMMY_ANCESTOR_TYPE");
        }
        Check(Hash(path)==sha,"DUMMY_HASH");return path;
    }
    static bool Live(IntPtr process){
        uint status=WaitForSingleObject(process,0);
        if(status==258)return true;
        if(status==0)return false;
        throw Win32("HANDLE_WAIT");
    }
    static LaunchIdentity Observe(IntPtr process,int expectedPid,string expectedPath,string expectedSha){
        if(!Live(process))throw new NativeFailure("PROCESS_EXITED_BEFORE_QUERY");
        uint pid=GetProcessId(process);
        if(pid==0)throw Win32("HANDLE_PID");
        if(pid!=(uint)expectedPid)throw new NativeFailure("HANDLE_RETURNED_PID");
        long created,exited,kernel,user;
        if(!GetProcessTimes(process,out created,out exited,out kernel,out user))throw Win32("HANDLE_START");
        var image=new StringBuilder(32768);uint length=32768;
        if(!QueryFullProcessImageNameW(process,0,image,ref length))throw Win32("HANDLE_IMAGE");
        if(length==0||length!=(uint)image.Length||length>=32768||!String.Equals(image.ToString(),expectedPath,StringComparison.OrdinalIgnoreCase))
            throw new NativeFailure("HANDLE_IMAGE_MISMATCH");
        uint session;
        if(!ProcessIdToSessionId(pid,out session))throw Win32("HANDLE_SESSION");
        string hash=Hash(expectedPath);
        if(hash!=expectedSha)throw new NativeFailure("HANDLE_IMAGE_HASH");
        if(!Live(process))throw new NativeFailure("PROCESS_EXITED_AFTER_QUERY");
        return new LaunchIdentity((int)pid,(int)session,DateTime.FromFileTimeUtc(created).Ticks,image.ToString(),hash);
    }
    sealed class Owner {
        internal long Hwnd;internal int Pid;internal bool Expected;
    }
    static Owner ObserveOwner(long reported,int expectedPid){
        IntPtr hwnd=new IntPtr(reported);
        if(hwnd==IntPtr.Zero||!IsWindow(hwnd))throw new NativeFailure("DUMMY_HWND_ABSENT");
        uint pid;
        if(GetWindowThreadProcessId(hwnd,out pid)==0)throw Win32("DUMMY_HWND_THREAD");
        if(pid!=(uint)expectedPid)throw new NativeFailure("DUMMY_HWND_WRONG_PID");
        var klass=new StringBuilder(32);
        if(GetClassNameW(hwnd,klass,32)<=0)throw Win32("DUMMY_HWND_CLASS");
        // Our own dummy explicitly created HWND_MESSAGE; never inspect any
        // unrelated window, never attempt show/activate/focus/input.
        return new Owner{Hwnd=reported,Pid=(int)pid,Expected=String.Equals(klass.ToString(),"Static",StringComparison.OrdinalIgnoreCase)&&!IsWindowVisible(hwnd)};
    }
    static Process StartFixed(string path){
        return Process.Start(new ProcessStartInfo(path){
            WorkingDirectory=Path.GetDirectoryName(path),UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true});
    }
    static bool CreateReceipt(string path,byte[] bytes){
        if(bytes==null||bytes.Length==0||bytes.Length>4096)return false;
        try{
            using(var stream=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                stream.Write(bytes,0,bytes.Length);stream.Flush(true);
            }
            if((File.GetAttributes(path)&(FileAttributes.ReparsePoint|FileAttributes.Directory))!=0)return false;
            using(var stream=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read)){
                if(stream.Length!=bytes.Length)return false;
                byte[] actual=new byte[bytes.Length];int n=0;
                while(n<actual.Length){int got=stream.Read(actual,n,actual.Length-n);if(got<=0)return false;n+=got;}
                return stream.ReadByte()==-1&&actual.SequenceEqual(bytes);
            }
        }catch(IOException){return false;}catch(UnauthorizedAccessException){return false;}
    }
    static int Main(){
        Process child=null,early=null;
        SplitLaunchState state=null,earlyState=null;
        try{
            string path=DummyPath("SplitLaunchDummy.exe",DummyBuildPins.NormalSha);
            string earlyPath=DummyPath("SplitLaunchEarlyDummy.exe",DummyBuildPins.EarlySha);
            string receiptPath=Path.Combine(Path.GetDirectoryName(path),"native-dummy-receipt.txt");
            string collisionPath=Path.Combine(Path.GetDirectoryName(path),"receipt-collision-synthetic.txt");
            Check(!File.Exists(receiptPath)&&!File.Exists(collisionPath),"EXISTING_TEST_RECEIPT");
            int session;using(Process self=Process.GetCurrentProcess()){session=self.SessionId;}
            state=new SplitLaunchState(path,DummyBuildPins.NormalSha,session);
            Check(state.Issue(),"ISSUE_NORMAL");
            child=StartFixed(path);Check(child!=null&&state.Returned(child.Id),"RETURNED_NORMAL");
            IntPtr handle=child.Handle;
            LaunchIdentity bound=Observe(handle,child.Id,path,DummyBuildPins.NormalSha);
            Check(state.BindProcess(bound,true),"BIND_NATIVE_PROCESS");
            Task<string> line=child.StandardOutput.ReadLineAsync();
            Check(line.Wait(2000)&&line.Result!=null&&line.Result.Length<48&&line.Result.StartsWith("DUMMY_HWND=",StringComparison.Ordinal),"READ_DUMMY_OWNER");
            long hwnd;
            Check(Int64.TryParse(line.Result.Substring("DUMMY_HWND=".Length),NumberStyles.AllowHexSpecifier,CultureInfo.InvariantCulture,out hwnd)&&hwnd!=0,"PARSE_DUMMY_OWNER");
            Owner own=ObserveOwner(hwnd,child.Id);LaunchIdentity current=Observe(handle,child.Id,path,DummyBuildPins.NormalSha);
            Check(state.BindOwner(current,true,own.Hwnd,own.Pid,own.Expected),"BIND_NATIVE_OWNER");
            // Separate receipt preparation, create-new/sync/readback and final live identity recheck.
            own=ObserveOwner(hwnd,child.Id);
            byte[] bytes=state.Receipt(Observe(handle,child.Id,path,DummyBuildPins.NormalSha),Live(handle),own.Hwnd,own.Pid,own.Expected);
            Check(bytes!=null,"PREPARE_NATIVE_RECEIPT");
            bool written=CreateReceipt(receiptPath,bytes);
            Owner after=ObserveOwner(hwnd,child.Id);LaunchIdentity final=Observe(handle,child.Id,path,DummyBuildPins.NormalSha);
            Check(state.ConfirmReceipt(written,final,Live(handle),after.Hwnd,after.Pid,after.Expected),"CONFIRM_NATIVE_RECEIPT");
            Check(state.Phase==LaunchPhase.ReceiptConfirmed&&state.LaunchAttempts==1&&!IsWindowVisible(new IntPtr(hwnd)),"NATIVE_NO_VISIBLE_UI");
            Console.WriteLine("Actual dummy: returned PID + retained handle creation time/image/session match; own invisible HWND; exact create-new receipt confirmed; one launch.");
            Check(child.WaitForExit(8000)&&child.ExitCode==0&&!Live(handle),"DUMMY_NATURAL_EXIT");
            child.Dispose();child=null;
            // A second, separate scenario uses only the separately pinned immediately-exiting dummy.
            earlyState=new SplitLaunchState(earlyPath,DummyBuildPins.EarlySha,session);
            Check(earlyState.Issue(),"ISSUE_EARLY");
            early=StartFixed(earlyPath);Check(early!=null&&earlyState.Returned(early.Id),"RETURNED_EARLY");
            IntPtr earlyHandle=early.Handle;
            uint wait=WaitForSingleObject(earlyHandle,3000);
            Check(wait==0&&early.WaitForExit(1000)&&early.ExitCode==0&&!Live(earlyHandle),"EARLY_NATURAL_EXIT");
            Check(!earlyState.BindProcess(null,false)&&earlyState.HoldCode=="PROCESS_IDENTITY"&&earlyState.FailedPhase==LaunchPhase.Returned,
                "EARLY_BIND_REFUSAL");
            Check(!earlyState.Issue()&&earlyState.LaunchAttempts==1,"EARLY_NO_RELAUNCH");
            early.Dispose();early=null;
            Console.WriteLine("Actual early dummy: retained handle signaled at natural exit; process bind refused; no owner/receipt or second launch.");
            // Real create-new collision against an agent-owned synthetic sentinel;
            // no child launch, no overwrite or user file access.
            byte[] sentinel=Encoding.ASCII.GetBytes("synthetic existing receipt\n");
            using(var f=new FileStream(collisionPath,FileMode.CreateNew,FileAccess.Write,FileShare.None)){f.Write(sentinel,0,sentinel.Length);f.Flush(true);}
            Check(!CreateReceipt(collisionPath,bytes)&&File.ReadAllBytes(collisionPath).SequenceEqual(sentinel),"RECEIPT_COLLISION_PRESERVED");
            Console.WriteLine("Actual receipt collision: create-new refused; sentinel bytes unchanged. Native checks: "+checks+" passed.");
            return 0;
        }catch(NativeFailure e){
            if(state!=null)state.Hold(e.Code);if(earlyState!=null)earlyState.Hold(e.Code);
            Console.WriteLine("HOLD "+e.Code);return 1;
        }catch(Exception e){
            // Fixed exception type, never raw message, path or token.
            Console.WriteLine("HOLD managed category "+e.GetType().Name);return 2;
        }finally{
            // Never force-stop a process. Both exact dummies naturally exit.
            if(child!=null){try{child.WaitForExit(8000);}catch(InvalidOperationException){}finally{child.Dispose();}}
            if(early!=null){try{early.WaitForExit(8000);}catch(InvalidOperationException){}finally{early.Dispose();}}
        }
    }
}
