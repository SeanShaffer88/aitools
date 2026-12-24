using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

// Only shared read-only snapshot/serialization methods and synthetic files
// under a new test temp directory. No recorder/installer/process code linked.
internal static class FixtureReceiptDataCases
{
    private static readonly string[] Roles={"install","installer-state","user-state","portable-old","portable-new"};
    private static Dictionary<string,object> Obj(params object[] pairs){
        var rows=new Dictionary<string,object>();for(int i=0;i<pairs.Length;i+=2)rows.Add((string)pairs[i],pairs[i+1]);return rows;
    }
    private static string Hash(byte[] b){using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(b)).Replace("-","").ToLowerInvariant();}
    private static string Scope(string p){return Hash(Encoding.UTF8.GetBytes(Path.GetFullPath(p).TrimEnd('\\').ToLowerInvariant()));}
    private static int count;
    private static void Check(bool value){count++;if(!value)throw new Exception("Data fixture case "+count+" failed");}
    private static void Main(string[] args){
        if(args.Length!=1||!Path.IsPathRooted(args[0])||Directory.EnumerateFileSystemEntries(args[0]).Any())throw new Exception("Empty absolute scratch required");
        string root=args[0];string install=Path.Combine(root,"install"), state=Path.Combine(root,"user-state");
        Directory.CreateDirectory(install);Directory.CreateDirectory(state);Directory.CreateDirectory(Path.Combine(state,"nested"));
        byte[] a=Encoding.UTF8.GetBytes("synthetic image bytes"),b=Encoding.UTF8.GetBytes("synthetic note bytes");
        File.WriteAllBytes(Path.Combine(install,"LabFixture.exe"),a);
        File.WriteAllBytes(Path.Combine(state,"nested","document.txt"),b);
        var observations=Obj();var expected=Obj();var marks=new List<string>();
        long budget=128L*1024*1024;int entries=0;
        foreach(string role in Roles){
            var path=Path.Combine(root,role);
            observations.Add(role,FixtureReceiptData.Snapshot(path,ref budget,ref entries,marks.Add));
            object[] items=role=="install"?new object[]{Obj("path","LabFixture.exe","kind","file","size",a.Length,"sha256",Hash(a))}:
                role=="user-state"?new object[]{Obj("path","nested","kind","dir"),Obj("path","nested/document.txt","kind","file","size",b.Length,"sha256",Hash(b))}:new object[0];
            expected.Add(role,Obj("scope_sha256",Scope(path),"state",items.Length>0?"present":"absent","entries",items));
        }
        Check(entries==3&&budget==128L*1024*1024-a.Length-b.Length);
        Check(marks.Contains("snapshot-file-inspect")&&marks.Contains("snapshot-rows"));
        var readReg=Obj("id","install-version","scope_sha256",new string('a',64),"state","present","type","REG_SZ","sha256",new string('b',64));
        var policy=Obj("roots",expected,"registry",new object[]{new Dictionary<string,object>(readReg)});
        Check(FixtureReceiptData.StageMatches(policy,observations,readReg));
        var expectedImage=(Dictionary<string,object>)((object[])((Dictionary<string,object>)expected["install"])["entries"])[0];
        expectedImage["sha256"]=new string('c',64);Check(!FixtureReceiptData.StageMatches(policy,observations,readReg));
        expectedImage["sha256"]=Hash(a);Check(FixtureReceiptData.StageMatches(policy,observations,readReg));
        readReg["sha256"]=new string('d',64);Check(!FixtureReceiptData.StageMatches(policy,observations,readReg));
        readReg["sha256"]=new string('b',64);
        const long creation=130000000000000001L;
        var proof=Obj("pid",42,"creation",creation,"role","install","image","LabFixture.exe","sha256",Hash(a));
        var data=Obj("roots",observations,"registry",new object[]{readReg},"processes",Obj("started",new object[]{proof},"active",new object[]{proof},"exited",new object[0]));
        byte[] raw=FixtureReceiptData.Serialize(data);Check(raw.SequenceEqual(FixtureReceiptData.Serialize(data)));
        var decoded=(Dictionary<string,object>)new JavaScriptSerializer().DeserializeObject(Encoding.UTF8.GetString(raw));
        var active=(object[])((Dictionary<string,object>)decoded["processes"])["active"];
        Check((long)((Dictionary<string,object>)active[0])["creation"]==creation);
        Check(FixtureReceiptData.StageMatches(policy,(Dictionary<string,object>)decoded["roots"],readReg));
        bool refusal=false;try{FixtureReceiptData.Serialize(new string('z',262145));}catch(InvalidOperationException){refusal=true;}catch(InvalidDataException){refusal=true;}
        Check(refusal);
        Check(File.ReadAllBytes(Path.Combine(install,"LabFixture.exe")).SequenceEqual(a)&&File.ReadAllBytes(Path.Combine(state,"nested","document.txt")).SequenceEqual(b));
        Console.WriteLine("Receipt data: "+count+" synthetic checks passed");
    }
}
