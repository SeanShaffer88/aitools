using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Principal;

// Fixed self-contained inert child only. No installer, recorder or external
// command linked; the child waits for its anonymous stdin pipe to close.
internal static class FixtureOwnedProcessIdentityCases
{
    private static void Check(bool value,string name){if(!value)throw new Exception(name);}
    private static bool legacyFailure,legacyWaitSuccess;
    private static Process ObserveExactChild(string image,int pid)
    {
        Process found=null;
        foreach(var candidate in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(image)))
        {
            if(candidate.Id==pid){Check(found==null,"ambiguous-test-child");found=candidate;}
            else candidate.Dispose();
        }
        Check(found!=null,"missing-test-child");return found;
    }
    private static void Scenario(string image,string sid,string childMode,uint expected)
    {
        var start=new ProcessStartInfo(image,childMode){UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true};
        using(var child=Process.Start(start))
        using(var observed=ObserveExactChild(image,child.Id))
        using(var identity=new FixtureOwnedProcessIdentity(observed.Id,image,sid,_=>{}))
        {
            Check(identity.Pid==child.Id&&identity.Creation>0,"exact-identity");
            Check(identity.IsActive(),"child-active-before");
            bool refused=false;
            try{identity.WaitForTermination(0,_=>{});}
            catch(InvalidDataException ex){refused=ex.Message=="fixture:owned-exit-timeout";}
            Check(refused,"reject-running");
            // Exact fixed synthetic child exits itself; this observer does not
            // terminate it or reopen the PID after exit.
            // EOF is the gate, not an encoding-dependent byte; close only after liveness refusal.
            child.StandardInput.Close();
            var exit=identity.WaitForTermination(10000,_=>{});
            Check(child.WaitForExit(1000),"direct-child-wait");
            Console.WriteLine("expected-exit="+expected+"; held-exit="+exit.ExitCode+"; direct-exit="+unchecked((uint)child.ExitCode));
            Check(exit.ExitTime>=identity.Creation&&exit.ExitCode==expected,"exact-exit");
            Check(!identity.IsActive(),"child-exited");
            Check(identity.WaitForTermination(0,_=>{}).ExitCode==expected,"held-exit-recheck");
            // Comparison only; same previously enumerated Process instance.
            // Framework implementation may retain/calculate exit status in
            // some configurations. Do not turn a legacy success into failure.
            if(observed.WaitForExit(1000)){
                legacyWaitSuccess=true;
                try{int old=observed.ExitCode;Check(unchecked((uint)old)==expected,"managed-exit-mismatch");}
                catch(InvalidOperationException){legacyFailure=true;}
            }
            Check(child.WaitForExit(1000)&&unchecked((uint)child.ExitCode)==expected,"direct-child-independent-code");
            Console.WriteLine("held-exit-code="+exit.ExitCode+"; termination-time verified; running wait refused");
        }
    }
    private static int Main(string[] args)
    {
        if(args.Length==1)
        {
            int code=args[0]=="--child-zero"?0:args[0]=="--child-nonzero"?17:args[0]=="--child-259"?259:-1;
            if(code<0)return 125;
            using(var input=Console.OpenStandardInput()){
                // Discard only bounded stream-initialization bytes (e.g. a writer BOM).
                // The fixed child exits on EOF; no input byte selects its exit code.
                for(int count=0;count<=16;count++)if(input.ReadByte()==-1)return code;
                return 125;
            }
        }
        if(args.Length!=0)return 125;
        string image=Assembly.GetExecutingAssembly().Location;
        string sid=WindowsIdentity.GetCurrent().User.Value;
        Scenario(image,sid,"--child-zero",0);
        Scenario(image,sid,"--child-nonzero",17);
        Scenario(image,sid,"--child-259",259);
        Console.WriteLine("legacy-observed-wait-succeeded="+(legacyWaitSuccess?"true":"false"));
        Console.WriteLine("legacy-observed-exit-code-invalid-operation="+(legacyFailure?"true":"false"));
        Console.WriteLine("Held process identity: 3 synthetic child cases passed");
        return 0;
    }
}
