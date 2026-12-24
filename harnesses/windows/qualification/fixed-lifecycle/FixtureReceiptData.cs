using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

// Shared read-only receipt data implementation. No process launch, registry,
// native installer or command execution. Recorder supplies only fixed scopes.
internal static class FixtureReceiptData
{
    private static readonly UTF8Encoding Utf8=new UTF8Encoding(false,true);
    private static readonly string[] Roles={"install","installer-state","user-state","portable-old","portable-new"};
    private const long MaxFile=64L*1024*1024;
    internal static byte[] Serialize(object body){
        byte[] bytes=Utf8.GetBytes(new JavaScriptSerializer{MaxJsonLength=262144,RecursionLimit=24}.Serialize(body));
        Need(bytes.Length<=262144,"receipt-bound");return bytes;
    }
    private static Dictionary<string,object> Obj(params object[] pairs)
    {
        var result = new Dictionary<string,object>(StringComparer.Ordinal);
        for(int i=0;i<pairs.Length;i+=2) result.Add((string)pairs[i],pairs[i+1]);
        return result;
    }
    private static Dictionary<string,object> Map(object value) { var d=value as Dictionary<string,object>; Need(d!=null,"json-object"); return d; }
    private static object[] Arr(object value) { var a=value as object[]; Need(a!=null,"json-array"); return a; }
    private static string Str(object value) { var s=value as string; Need(s!=null,"json-string"); return s; }
    private static long Num(object value) { Need(value is int || value is long,"json-integer"); return Convert.ToInt64(value,CultureInfo.InvariantCulture); }
    private static bool Eq(object a,object b) { if(a==null || b==null)return a==b; if(a is int || a is long) return (b is int || b is long)&&Num(a)==Num(b); return a.Equals(b); }
    private static void Need(bool condition,string code) { if(!condition)throw new InvalidDataException("fixture:"+code); }
    private static string Digest(byte[] bytes) { using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(bytes)).Replace("-","").ToLowerInvariant(); }
    private static string Hash(string value) { return Digest(Utf8.GetBytes(value)); }
    private static string Scope(string p) { return Hash(Path.GetFullPath(p).TrimEnd('\\').ToLowerInvariant()); }
    private static bool Same(string a,string b) { return String.Equals(Path.GetFullPath(a).TrimEnd('\\'),Path.GetFullPath(b).TrimEnd('\\'),StringComparison.OrdinalIgnoreCase); }
    private static bool Shape(string s,string pattern) { return Regex.IsMatch(s,pattern,RegexOptions.CultureInvariant); }
    private static void Keys(Dictionary<string,object> d,params string[] keys) { Need(d.Count==keys.Length && keys.All(d.ContainsKey),"json-keys"); }
    private static bool Exists(string p) { try { File.GetAttributes(p); return true; } catch(FileNotFoundException){return false;} catch(DirectoryNotFoundException){return false;} }
    private static void Ancestors(string p)
    {
        string n=Path.GetFullPath(p);
        while(n!=null) {
            if(Exists(n)) Need((File.GetAttributes(n)&(FileAttributes.ReparsePoint|FileAttributes.Device))==0,"linked-ancestor");
            n=Path.GetDirectoryName(n);
        }
    }
    private static FixtureRecorderNative.Observation Inspect(string p,long max=MaxFile) { return FixtureRecorderNative.Inspect(p,max); }
    internal static Dictionary<string,object> Snapshot(string root,ref long budget,ref int count,Action<string> mark)
    {
        mark("snapshot-ancestors");Ancestors(root);
        var rows=new List<Dictionary<string,object>>();
        if(!Exists(root))return Obj("scope_sha256",Scope(root),"state","absent","entries",rows);
        Need(Directory.Exists(root),"root-not-directory");
        var pending=new Stack<string>();pending.Push(root);
        while(pending.Count!=0){
            string dir=pending.Pop();Ancestors(dir);
            mark("snapshot-enumeration");foreach(string entry in Directory.EnumerateFileSystemEntries(dir)){
                Need(++count<=512,"inventory-limit");FileAttributes attr=File.GetAttributes(entry);
                Need((attr&(FileAttributes.ReparsePoint|FileAttributes.Device))==0,"inventory-link");
                string rel=entry.Substring(root.Length+1).Replace('\\','/');Need(rel.Length<=480,"relative-path-bound");
                foreach(string part in rel.Split('/')){
                    Need(Shape(part,@"\A[A-Za-z0-9_. -]{1,100}\z")&&part!="."&&part!=".."&&!Shape(part,@"[ .]\z")&&
                         !Shape(part,@"(?i)\A(\.env|credentials?|secrets?|passwords?|tokens?)(\.|\z)")&&
                         !Shape(part,@"(?i)\.(pem|key|p12|pfx|kdbx|ppk)\z")&&
                         !Shape(part,@"(?i)\A(\.git|\.ssh|\.aws|\.gnupg|\.kube|id_rsa|id_ed25519|\.npmrc|\.pypirc)\z"),"private-or-unsupported-path");
                }
                if((attr&FileAttributes.Directory)!=0){rows.Add(Obj("path",rel,"kind","dir"));pending.Push(entry);}
                else {
                    Need(new FileInfo(entry).Length<=budget,"snapshot-byte-budget");
                    mark("snapshot-file-inspect");var f=Inspect(entry,Math.Min(MaxFile,budget));budget-=f.Size;
                    rows.Add(Obj("path",rel,"kind","file","size",f.Size,"sha256",f.Sha256));
                }
            }
        }
        mark("snapshot-rows");return Obj("scope_sha256",Scope(root),"state","present","entries",rows.OrderBy(x=>Str(x["path"]),StringComparer.Ordinal).Cast<object>().ToArray());
    }
    internal static bool StageMatches(Dictionary<string,object> expected,Dictionary<string,object> roots,Dictionary<string,object> registry)
    {
        var expectRoots=Map(expected["roots"]);
        foreach(string role in Roles){
            var want=Map(expectRoots[role]);var have=Map(roots[role]);
            if(!Eq(want["scope_sha256"],have["scope_sha256"])||!Eq(want["state"],have["state"]))return false;
            var wantRows=Arr(want["entries"]);
            var haveRows=((IEnumerable)have["entries"]).Cast<object>().Select(Map).ToArray();
            if(wantRows.Length!=haveRows.Length)return false;
            foreach(var expectedItem in wantRows.Select(Map)){
                var observed=haveRows.Where(x=>Eq(x["path"],expectedItem["path"])).ToArray();if(observed.Length!=1)return false;
                var actual=observed[0];string kind=Str(expectedItem["kind"]);
                if(kind=="generated-file"){
                    long cap=Num(expectedItem["max_bytes"]);
                    if(role!="installer-state"||!Eq(actual["kind"],"file")||!Str(expectedItem["path"]).EndsWith(".json",StringComparison.Ordinal)||
                       cap<1||cap>262144||Num(actual["size"])>cap||String.IsNullOrWhiteSpace(Str(expectedItem["reason"])))return false;
                }else if(kind=="file"){
                    if(!Eq(actual["kind"],"file")||!Eq(actual["size"],expectedItem["size"])||!Eq(actual["sha256"],expectedItem["sha256"]))return false;
                }else if(kind!="dir"||!Eq(actual["kind"],"dir"))return false;
            }
        }
        var reg=Arr(expected["registry"]);if(reg.Length!=1)return false;var row=Map(reg[0]);
        return new[]{"id","scope_sha256","state","type","sha256"}.All(k=>Eq(row[k],registry[k]));
    }
}
