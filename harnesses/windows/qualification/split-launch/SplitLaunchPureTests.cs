using System;
using System.Text;
internal static class SplitLaunchPureTests {
    static int checks;const string Img="X:\\synthetic\\dummy.exe",Sha="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
    static void Check(bool ok){if(!ok)throw new InvalidOperationException("check "+(checks+1));checks++;}
    static LaunchIdentity Id(int pid=42,int session=7,long start=100,string image=Img,string sha=Sha){return new LaunchIdentity(pid,session,start,image,sha);}
    static SplitLaunchState New(){return new SplitLaunchState(Img,Sha,7);}
    static SplitLaunchState Returned(){var s=New();Check(s.Issue()&&s.Returned(42));return s;}
    static SplitLaunchState Process(){var s=Returned();Check(s.BindProcess(Id(),true));return s;}
    static SplitLaunchState Owner(){var s=Process();Check(s.BindOwner(Id(),true,0xCAFE,42,true));return s;}
    static int Main(){
      var ok=Owner();byte[] receipt=ok.Receipt(Id(),true,0xCAFE,42,true);
      Check(receipt!=null&&Encoding.UTF8.GetString(receipt).Contains("attempts=1")&&
         !Encoding.UTF8.GetString(receipt).Contains(Img));Check(ok.ConfirmReceipt(true,Id(),true,0xCAFE,42,true)&&ok.Phase==LaunchPhase.ReceiptConfirmed);
      var issued=New();Check(issued.Issue());issued.Hold("START_EXCEPTION");Check(!issued.Issue()&&issued.LaunchAttempts==1&&issued.FailedPhase==LaunchPhase.Issued&&issued.HoldCode=="START_EXCEPTION");
      var twice=New();Check(twice.Issue()&&!twice.Issue()&&twice.Phase==LaunchPhase.Held&&twice.LaunchAttempts==1);
      var invalid=New();Check(invalid.Issue()&&!invalid.Returned(0)&&invalid.HoldCode=="RETURNED_PID_INVALID");
      foreach(var identity in new[]{Id(pid:43),Id(session:8),Id(start:0),Id(image:"X:\\synthetic\\other.exe"),Id(sha:new string('B',64))}){
        var s=Returned();Check(!s.BindProcess(identity,true)&&s.HoldCode=="PROCESS_IDENTITY");
      }
      var dead=Returned();Check(!dead.BindProcess(Id(),false)&&dead.HoldCode=="PROCESS_IDENTITY");
      var stale=Process();Check(!stale.BindOwner(Id(start:101),true,0xCAFE,42,true)&&stale.HoldCode=="OWNER_IDENTITY");
      var wrongOwner=Process();Check(!wrongOwner.BindOwner(Id(),true,0xCAFE,43,true)&&wrongOwner.HoldCode=="OWNER_IDENTITY");
      var wrongClass=Process();Check(!wrongClass.BindOwner(Id(),true,0xCAFE,42,false)&&wrongClass.HoldCode=="OWNER_IDENTITY");
      var absent=Process();Check(!absent.BindOwner(Id(),true,0,42,true)&&absent.HoldCode=="OWNER_IDENTITY");
      var swapped=Owner();Check(swapped.Receipt(Id(),true,0xBEEF,42,true)==null&&swapped.HoldCode=="RECEIPT_IDENTITY");
      var receiptFail=Owner();Check(receiptFail.Receipt(Id(),true,0xCAFE,42,true)!=null);Check(!receiptFail.ConfirmReceipt(false,Id(),true,0xCAFE,42,true)&&receiptFail.HoldCode=="RECEIPT_IO_OR_MISMATCH"&&receiptFail.LaunchAttempts==1);
      Check(!receiptFail.Issue()&&receiptFail.LaunchAttempts==1&&receiptFail.HoldCode=="RECEIPT_IO_OR_MISMATCH");
      var unprepared=Owner();Check(!unprepared.ConfirmReceipt(true,Id(),true,0xCAFE,42,true)&&unprepared.HoldCode=="RECEIPT_CONFIRM_PHASE");
      var finalStale=Owner();Check(finalStale.Receipt(Id(),true,0xCAFE,42,true)!=null);
      Check(!finalStale.ConfirmReceipt(true,Id(start:101),true,0xCAFE,42,true)&&finalStale.HoldCode=="RECEIPT_FINAL_IDENTITY");
      Console.WriteLine("Pure split launch/owner/receipt checks: "+checks+" passed.");return 0;
    }
}
