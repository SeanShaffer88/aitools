// SPDX-License-Identifier: MIT
// Fixed binary protocol. No paths, commands, generic PID input or variable frames.
using System.Buffers.Binary;
using System.Security.Cryptography;
internal enum Kind : int { Hello=1, Offer=2, Ack=3, Running=4, Pair=5, Stop=6, Done=7, ObserverOffer=8, ObserverAck=9 }
internal enum Scenario : int { Normal=1, GuardLoss=2, SupervisorLoss=3, WrongAck=4, MissingAck=5, Replay=6, BadOffer=7, ForeignPeer=8 }
internal enum Rejection { Malformed, WrongKind, WrongCase, WrongNonce, WrongFields, PeerEof, ReadTimeout, Unknown }
internal sealed class ProtocolRejection : IOException { internal Rejection Code {get;} internal ProtocolRejection(Rejection code):base(code.ToString()){Code=code;} }
internal static class RefusalPolicy {
 internal static Rejection ExpectedAck(Scenario c)=>c switch {Scenario.WrongAck=>Rejection.WrongNonce,Scenario.MissingAck=>Rejection.ReadTimeout,Scenario.Replay=>Rejection.WrongKind,Scenario.BadOffer=>Rejection.PeerEof,_=>Rejection.Unknown};
 internal static bool MatchesAck(Scenario c,Rejection observed)=>observed!=Rejection.Unknown&&ExpectedAck(c)==observed;
 internal static string ExpectedGuard(Scenario c)=>c switch {Scenario.WrongAck=>"sent-wrong-nonce",Scenario.MissingAck=>"withheld-ack",Scenario.Replay=>"replayed-hello",Scenario.BadOffer=>"exact-time-mismatch",_=>"unknown"};
 internal static bool MatchesGuard(Scenario c,string observed)=>ExpectedGuard(c)!="unknown"&&ExpectedGuard(c)==observed;
}
internal readonly record struct Frame(Kind Kind, Scenario Case, Guid Nonce, long Job=0,long Child=0,uint Pid=0,long Creation=0) {
 internal const int Bytes=64;
 internal byte[] Encode() {
  var b=new byte[Bytes];BinaryPrimitives.WriteUInt32LittleEndian(b,0x31534344);
  BinaryPrimitives.WriteInt32LittleEndian(b.AsSpan(4),(int)Kind);
  BinaryPrimitives.WriteInt32LittleEndian(b.AsSpan(8),(int)Case);
  Nonce.TryWriteBytes(b.AsSpan(12,16));
  BinaryPrimitives.WriteInt64LittleEndian(b.AsSpan(28),Job);
  BinaryPrimitives.WriteInt64LittleEndian(b.AsSpan(36),Child);
  BinaryPrimitives.WriteUInt32LittleEndian(b.AsSpan(44),Pid);
  BinaryPrimitives.WriteInt64LittleEndian(b.AsSpan(48),Creation);
  return b;
 }
 internal static Frame Decode(byte[] b,Kind expected,Scenario expectedCase,Guid nonce) {
  if(b.Length!=Bytes||BinaryPrimitives.ReadUInt32LittleEndian(b)!=0x31534344||
     b.AsSpan(56,8).ToArray().Any(x=>x!=0))throw new ProtocolRejection(Rejection.Malformed);
  var f=new Frame((Kind)BinaryPrimitives.ReadInt32LittleEndian(b.AsSpan(4)),(Scenario)BinaryPrimitives.ReadInt32LittleEndian(b.AsSpan(8)),
      new Guid(b.AsSpan(12,16)),BinaryPrimitives.ReadInt64LittleEndian(b.AsSpan(28)),BinaryPrimitives.ReadInt64LittleEndian(b.AsSpan(36)),
      BinaryPrimitives.ReadUInt32LittleEndian(b.AsSpan(44)),BinaryPrimitives.ReadInt64LittleEndian(b.AsSpan(48)));
  if(!Enum.IsDefined(f.Kind)||!Enum.IsDefined(f.Case))throw new ProtocolRejection(Rejection.Malformed);
  if(f.Case!=expectedCase)throw new ProtocolRejection(Rejection.WrongCase);
  if(f.Nonce==Guid.Empty||f.Nonce!=nonce)throw new ProtocolRejection(Rejection.WrongNonce);
  if(f.Kind!=expected)throw new ProtocolRejection(Rejection.WrongKind);
  if(f.Kind is global::Kind.ObserverOffer or global::Kind.ObserverAck){
   if(f.Case!=Scenario.SupervisorLoss)throw new ProtocolRejection(Rejection.WrongCase);
   if(f.Kind==global::Kind.ObserverOffer?(f.Job!=0||f.Child!=0||f.Pid==0||f.Creation<=0):(f.Job!=0||f.Child!=0||f.Pid!=0||f.Creation!=0))throw new ProtocolRejection(Rejection.WrongFields);
  }else if(f.Kind==global::Kind.Offer?(f.Job<=0||f.Child<=0||f.Job==f.Child||f.Pid==0||f.Creation<=0):(f.Job!=0||f.Child!=0||f.Pid!=0||f.Creation!=0))
      throw new ProtocolRejection(Rejection.WrongFields);
  return f;
 }
}
internal sealed class ProtocolGate {
 internal bool Failed {get;private set;}
 internal bool Acked {get;private set;}
 internal bool Resumed {get;private set;}
 internal void Refuse()=>Failed=true;
 internal bool Ack(bool peer,bool custody,bool exact,bool timely) {
  if(Failed||Acked||Resumed||!peer||!custody||!exact||!timely){Refuse();return false;}
  Acked=true;return true;
 }
 internal bool Resume(bool rechecked) {
  if(Failed||!Acked||Resumed||!rechecked){Refuse();return false;}Resumed=true;return true;
 }
 internal bool IsSuccess(bool bothSignaled,bool countZero,bool listZero,bool receiptExact)=>!Failed&&Resumed&&bothSignaled&&countZero&&listZero&&receiptExact;
}
internal static class ProtocolTests {
 internal static int Run() {
  int checks=0;void Check(bool value){if(!value)throw new InvalidOperationException("pure assertion");checks++;}
  var n=Guid.NewGuid();var offer=new Frame(Kind.Offer,Scenario.Normal,n,16,20,100,12345);
  Check(Frame.Decode(offer.Encode(),Kind.Offer,Scenario.Normal,n)==offer);
  void Reject(Frame frame,Rejection expected,Kind kind=Kind.Offer,Scenario c=Scenario.Normal,Guid? nonce=null) {
   Rejection? refused=null;try{_=Frame.Decode(frame.Encode(),kind,c,nonce??n);}catch(ProtocolRejection ex){refused=ex.Code;}Check(refused==expected);
  }
  Reject(offer with{Nonce=Guid.Empty},Rejection.WrongNonce);Reject(offer with{Nonce=Guid.NewGuid()},Rejection.WrongNonce);Reject(offer with{Case=Scenario.GuardLoss},Rejection.WrongCase);
  Reject(offer,Rejection.WrongKind,Kind.Ack);Reject(offer with{Job=0},Rejection.WrongFields);Reject(offer with{Child=0},Rejection.WrongFields);Reject(offer with{Child=16},Rejection.WrongFields);
  Reject(offer with{Pid=0},Rejection.WrongFields);Reject(offer with{Creation=0},Rejection.WrongFields);Reject(new Frame(Kind.Ack,Scenario.Normal,n,16),Rejection.WrongFields,Kind.Ack);
  Reject(offer with{Kind=(Kind)99},Rejection.Malformed);
  var observer=new Frame(Kind.ObserverOffer,Scenario.SupervisorLoss,n,0,0,100,12345);
  var observerAck=new Frame(Kind.ObserverAck,Scenario.SupervisorLoss,n);
  Check(Frame.Decode(observer.Encode(),Kind.ObserverOffer,Scenario.SupervisorLoss,n)==observer);
  Check(Frame.Decode(observerAck.Encode(),Kind.ObserverAck,Scenario.SupervisorLoss,n)==observerAck);
  Reject(observer with{Case=Scenario.Normal},Rejection.WrongCase,Kind.ObserverOffer,Scenario.Normal);
  Reject(observer with{Nonce=Guid.Empty},Rejection.WrongNonce,Kind.ObserverOffer,Scenario.SupervisorLoss);
  Reject(observer with{Job=16},Rejection.WrongFields,Kind.ObserverOffer,Scenario.SupervisorLoss);
  Reject(observer with{Child=20},Rejection.WrongFields,Kind.ObserverOffer,Scenario.SupervisorLoss);
  Reject(observer with{Pid=0},Rejection.WrongFields,Kind.ObserverOffer,Scenario.SupervisorLoss);
  Reject(observer with{Creation=0},Rejection.WrongFields,Kind.ObserverOffer,Scenario.SupervisorLoss);
  Reject(observer,Rejection.WrongKind,Kind.ObserverAck,Scenario.SupervisorLoss);
  Reject(observerAck with{Pid=100},Rejection.WrongFields,Kind.ObserverAck,Scenario.SupervisorLoss);
  Reject(observerAck with{Case=Scenario.Normal},Rejection.WrongCase,Kind.ObserverAck,Scenario.Normal);
  var b=offer.Encode();b[63]=1;try{_=Frame.Decode(b,Kind.Offer,Scenario.Normal,n);Check(false);}catch(ProtocolRejection ex){Check(ex.Code==Rejection.Malformed);}
  foreach(Scenario c in Enum.GetValues<Scenario>())foreach(Rejection rejected in Enum.GetValues<Rejection>()){
   bool expected=(c==Scenario.WrongAck&&rejected==Rejection.WrongNonce)||(c==Scenario.Replay&&rejected==Rejection.WrongKind)||(c==Scenario.MissingAck&&rejected==Rejection.ReadTimeout)||(c==Scenario.BadOffer&&rejected==Rejection.PeerEof);
   Check(RefusalPolicy.MatchesAck(c,rejected)==expected);
  }
  foreach(Scenario c in Enum.GetValues<Scenario>())foreach(string observed in new[]{"sent-wrong-nonce","withheld-ack","replayed-hello","exact-time-mismatch","unknown","native-query-error","other-io-error"}){
   bool expected=(c==Scenario.WrongAck&&observed=="sent-wrong-nonce")||(c==Scenario.MissingAck&&observed=="withheld-ack")||(c==Scenario.Replay&&observed=="replayed-hello")||(c==Scenario.BadOffer&&observed=="exact-time-mismatch");
   Check(RefusalPolicy.MatchesGuard(c,observed)==expected);
  }
  foreach(bool peer in new[]{false,true})foreach(bool custody in new[]{false,true})foreach(bool exact in new[]{false,true})foreach(bool timely in new[]{false,true}){
   var g=new ProtocolGate();bool expected=peer&&custody&&exact&&timely;Check(g.Ack(peer,custody,exact,timely)==expected);
   Check(g.Resume(true)==expected);Check(g.IsSuccess(true,true,true,true)==expected);
   if(!expected)Check(!g.Ack(true,true,true,true));
  }
  var missing=new ProtocolGate();Check(!missing.Resume(true));Check(!missing.Ack(true,true,true,true));
  var replay=new ProtocolGate();Check(replay.Ack(true,true,true,true));Check(!replay.Ack(true,true,true,true));Check(!replay.Resume(true));
  var stale=new ProtocolGate();Check(stale.Ack(true,true,true,true));Check(!stale.Resume(false));
  var success=new ProtocolGate();Check(success.Ack(true,true,true,true));Check(success.Resume(true));
  Check(!success.IsSuccess(false,true,true,true));Check(!success.IsSuccess(true,false,true,true));Check(!success.IsSuccess(true,true,false,true));Check(!success.IsSuccess(true,true,true,false));
  Check(success.IsSuccess(true,true,true,true));Check(!success.Resume(true));Check(!success.IsSuccess(true,true,true,true));
  return checks;
 }
}
