using System;
using System.Text;
using System.Globalization;

internal enum LaunchPhase { Ready, Issued, Returned, ProcessBound, OwnerBound, ReceiptPrepared, ReceiptConfirmed, Held }
internal sealed class LaunchIdentity {
    internal readonly int Pid, Session;
    internal readonly long StartUtcTicks;
    internal readonly string Image, Sha;
    internal LaunchIdentity(int pid,int session,long start,string image,string sha){
        Pid=pid;Session=session;StartUtcTicks=start;Image=image;Sha=sha;
    }
    internal bool Same(LaunchIdentity other){
        return other!=null&&Pid==other.Pid&&Session==other.Session&&StartUtcTicks==other.StartUtcTicks&&
          String.Equals(Image,other.Image,StringComparison.OrdinalIgnoreCase)&&String.Equals(Sha,other.Sha,StringComparison.Ordinal);
    }
}
internal sealed class SplitLaunchState {
    private readonly string expectedImage,expectedSha;
    private readonly int expectedSession;
    private LaunchIdentity bound;
    private int returnedPid;
    private long owner;
    internal LaunchPhase Phase {get;private set;}
    internal LaunchPhase FailedPhase {get;private set;}
    internal string HoldCode {get;private set;}
    internal int LaunchAttempts {get;private set;}
    internal SplitLaunchState(string expectedImage,string expectedSha,int expectedSession){
        if(String.IsNullOrEmpty(expectedImage)||String.IsNullOrEmpty(expectedSha)||expectedSha.Length!=64||!System.Text.RegularExpressions.Regex.IsMatch(expectedSha,"^[0-9A-F]{64}$")||expectedSession<0)throw new ArgumentException();
        this.expectedImage=expectedImage;this.expectedSha=expectedSha;this.expectedSession=expectedSession;Phase=LaunchPhase.Ready;
    }
    private bool Check(bool valid,string code){if(!valid)Hold(code);return valid;}
    // Only fixed caller-defined codes; no external error messages or paths.
    internal void Hold(string code){
        if(Phase==LaunchPhase.Held||Phase==LaunchPhase.ReceiptConfirmed)return;
        FailedPhase=Phase;HoldCode=code;Phase=LaunchPhase.Held;
    }
    internal bool Issue(){
        if(!Check(Phase==LaunchPhase.Ready,"LAUNCH_ALREADY_ISSUED"))return false;
        LaunchAttempts++;Phase=LaunchPhase.Issued;return true;
    }
    internal bool Returned(int pid){
        if(!Check(Phase==LaunchPhase.Issued&&pid>0,"RETURNED_PID_INVALID"))return false;
        returnedPid=pid;Phase=LaunchPhase.Returned;return true;
    }
    internal bool BindProcess(LaunchIdentity actual,bool live){
        if(!Check(Phase==LaunchPhase.Returned,"PROCESS_PHASE"))return false;
        if(!Check(live&&actual!=null&&actual.Pid==returnedPid&&actual.Session==expectedSession&&actual.StartUtcTicks>0&&
                String.Equals(actual.Image,expectedImage,StringComparison.OrdinalIgnoreCase)&&actual.Sha==expectedSha,"PROCESS_IDENTITY"))return false;
        bound=actual;Phase=LaunchPhase.ProcessBound;return true;
    }
    internal bool BindOwner(LaunchIdentity current,bool live,long hwnd,int ownerPid,bool classExpected){
        if(!Check(Phase==LaunchPhase.ProcessBound,"OWNER_PHASE"))return false;
        if(!Check(live&&bound.Same(current)&&hwnd!=0&&ownerPid==bound.Pid&&classExpected,"OWNER_IDENTITY"))return false;
        owner=hwnd;Phase=LaunchPhase.OwnerBound;return true;
    }
    internal byte[] Receipt(LaunchIdentity current,bool live,long currentOwner,int currentOwnerPid,bool ownerStillExpected){
        if(!Check(Phase==LaunchPhase.OwnerBound,"RECEIPT_PHASE"))return null;
        if(!Check(live&&bound.Same(current)&&owner==currentOwner&&currentOwnerPid==bound.Pid&&ownerStillExpected,"RECEIPT_IDENTITY"))return null;
        Phase=LaunchPhase.ReceiptPrepared;
        return new UTF8Encoding(false,true).GetBytes(String.Format(CultureInfo.InvariantCulture,
          "SPLIT-LAUNCH-RECEIPT-V1\nattempts={0}\nprocessBound=true\nownerBound=true\nimageSha256={1}\n",
          LaunchAttempts,bound.Sha));
    }
    internal bool ConfirmReceipt(bool createNewAndExactReadback,LaunchIdentity current,bool live,long currentOwner,int currentOwnerPid,bool ownerStillExpected){
        if(!Check(Phase==LaunchPhase.ReceiptPrepared,"RECEIPT_CONFIRM_PHASE"))return false;
        if(!Check(createNewAndExactReadback,"RECEIPT_IO_OR_MISMATCH"))return false;
        if(!Check(live&&bound.Same(current)&&owner==currentOwner&&currentOwnerPid==bound.Pid&&ownerStillExpected,"RECEIPT_FINAL_IDENTITY"))return false;
        Phase=LaunchPhase.ReceiptConfirmed;return true;
    }
}
