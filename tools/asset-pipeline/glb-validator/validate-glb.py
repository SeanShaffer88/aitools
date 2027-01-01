#!/usr/bin/env python3
"""Bounded optional local GLB validator. No network resource callback."""
from __future__ import annotations
import argparse, ctypes, hashlib, json, math, os, re, struct, subprocess, tempfile, threading, time
from contextlib import contextmanager, ExitStack
from ctypes import wintypes as w
from pathlib import Path
ROOT=Path(__file__).absolute().parent
NODE=Path(r"C:\Program Files\nodejs\node.exe")
MAX_INPUT=8*1024*1024
MAX_JSON=1024*1024
MAX_NODE=128*1024*1024
MAX_OUTPUT=64*1024
MAX_ISSUES=64
TIMEOUT=12
HEX=re.compile(r"[0-9A-Fa-f]{64}\Z")
PINS={
    NODE:"B1ACE379282A421FDD144E7B4B6870BEC23DABA268F8919E3405B307D7C5500E",
    ROOT/"validator-child.mjs":"24602DDEC341D8A429CD277EB317CD3ABF87207B80EC7A69DB7F1958FDA3036B",
    ROOT/"package/module.mjs":"D2A88775A8B22F61BE8E00644760F0F04B615FAD0FC5175FEFD40E0DA4DF2C8F",
    ROOT/"package/gltf_validator.dart.js":"B73A7B2D455AC217567725138B46D826A13D7D1BB0C88C15F7C571BFB349298C",
    ROOT/"package/package.json":"3578D16153FA237C72784588DA2E8FCCCC9CD3C1C58EF34C7912F0732D2F5FA6",
    ROOT/"package/LICENSE":"3DDF9BE5C28FE27DAD143A5DC76EEA25222AD1DD68934A047064E56ED2FA40C5",
    ROOT/"package/NOTICES":"933F161CA1E7B3EAD5A6CF93EBB3BF6CB67F0E79B38E08D2046F8CDC41CB78A3",
}
class Refused(Exception):pass
class Failed(Exception):pass
class Parser(argparse.ArgumentParser):
    def error(self,msg):raise Refused("ARGUMENTS")
def digest(data):return hashlib.sha256(data).hexdigest().upper()
def path_parts(s, require_glb=True):
    # Reject ambiguous Win32 aliases, device/UNC/ADS, relative paths and
    # normalization; only explicit conventional local drive-letter syntax.
    if not isinstance(s,str) or len(s)>240 or not re.match(r"^[A-Za-z]:\\",s):
        raise Refused("ABSOLUTE_LOCAL_PATH_REQUIRED")
    drive=s[:3];parts=s[3:].split("\\")
    if not parts or (require_glb and not parts[-1].lower().endswith(".glb")):raise Refused("GLB_REQUIRED")
    for p in parts:
        if not p or p in (".","..") or p[-1] in " ." or any(ord(c)<32 or c in '/:*?"<>|' for c in p):
            raise Refused("AMBIGUOUS_PATH")
        base=p.split(".")[0].split(" ")[0].upper()
        if base in {"CON","PRN","AUX","NUL","CONIN$","CONOUT$"} or re.fullmatch(r"(?:COM|LPT)[1-9¹²³]",base):
            raise Refused("DEVICE_PATH")
    return drive,parts

def winapi():
    if os.name!="nt":raise Refused("WINDOWS_REQUIRED")
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    class Info(ctypes.Structure):
        _fields_=[("attrs",w.DWORD),("created",w.FILETIME),("accessed",w.FILETIME),("written",w.FILETIME),
                  ("volume",w.DWORD),("size_hi",w.DWORD),("size_lo",w.DWORD),("links",w.DWORD),("index_hi",w.DWORD),("index_lo",w.DWORD)]
    def bind(n,ret,args):
        fn=getattr(k,n);fn.restype=ret;fn.argtypes=args;return fn
    return (Info,
      bind("CreateFileW",w.HANDLE,[w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]),
      bind("CloseHandle",w.BOOL,[w.HANDLE]),
      bind("GetFileInformationByHandle",w.BOOL,[w.HANDLE,ctypes.POINTER(Info)]),
      bind("GetFinalPathNameByHandleW",w.DWORD,[w.HANDLE,w.LPWSTR,w.DWORD,w.DWORD]),
      bind("GetFileType",w.DWORD,[w.HANDLE]),
      bind("GetDriveTypeW",w.UINT,[w.LPCWSTR]),
      bind("QueryDosDeviceW",w.DWORD,[w.LPCWSTR,w.LPWSTR,w.DWORD]),
      bind("ReadFile",w.BOOL,[w.HANDLE,w.LPVOID,w.DWORD,ctypes.POINTER(w.DWORD),w.LPVOID]),
      bind("SetFilePointerEx",w.BOOL,[w.HANDLE,ctypes.c_longlong,ctypes.POINTER(ctypes.c_longlong),w.DWORD]))

@contextmanager
def held_input(path,expected,*,require_glb=True,max_bytes=MAX_INPUT,capture=True):
    drive,parts=path_parts(path,require_glb)
    Info,create,close,getinfo,finalpath,filetype,drivetype,dosdevice,readfile,seek=winapi()
    if drivetype(drive)!=3:raise Refused("FIXED_LOCAL_DRIVE_REQUIRED")
    target=ctypes.create_unicode_buffer(4096)
    if not dosdevice(drive[:2],target,len(target)) or not re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+",target.value,re.I):
        raise Refused("DRIVE_ALIAS_OR_UNEXPECTED_DEVICE")
    handles=[]
    invalid=ctypes.c_void_p(-1).value
    def open_checked(p,leaf):
        # No FILE_SHARE_WRITE or FILE_SHARE_DELETE permits only read sharing.
        # Hold every real ancestor through validation. OPEN_REPARSE_POINT
        # checks the actual opened component rather than following its leaf.
        access=0x80000000 if leaf else 0x80  # GENERIC_READ / FILE_READ_ATTRIBUTES
        flags=0x00200000|(0x08000000 if leaf else 0x02000000) # OPEN_REPARSE_POINT / SEQUENTIAL_SCAN or BACKUP_SEMANTICS
        h=create(p,access,1,None,3,flags,None) # OPEN_EXISTING
        if h in (None,invalid):raise Refused("OPEN_OR_SHARE_REFUSED")
        handles.append(h)
        i=Info()
        if not getinfo(h,ctypes.byref(i)):raise Refused("FILE_ID_UNAVAILABLE")
        if i.attrs&0x400:raise Refused("REPARSE_POINT")
        if bool(i.attrs&0x10)==leaf or filetype(h)!=1:raise Refused("NOT_ORDINARY_FILE_OR_DIRECTORY")
        b=ctypes.create_unicode_buffer(4096);n=finalpath(h,b,len(b),0)
        if not n or n>=len(b) or b.value.casefold()!=("\\\\?\\"+p).casefold():
            raise Refused("FINAL_PATH_MISMATCH")
        if leaf and i.links!=1:raise Refused("HARDLINK_OR_UNKNOWN_LINK_COUNT")
        return h,i
    def info(h):
        i=Info()
        if not getinfo(h,ctypes.byref(i)):raise Refused("FILE_ID_UNAVAILABLE")
        return i
    def identity(i):
        return (i.attrs,i.volume,i.size_hi,i.size_lo,i.links,i.index_hi,i.index_lo,i.written.dwLowDateTime,i.written.dwHighDateTime)
    def read_exact(h,n,keep):
        if n<(20 if require_glb else 1) or n>max_bytes:raise Refused("INPUT_SIZE")
        if not seek(h,0,None,0):raise Refused("SEEK_FAILED")
        data=bytearray() if keep else None
        checksum=hashlib.sha256();total=0
        while total<n:
            want=min(65536,n-total);buf=ctypes.create_string_buffer(want);got=w.DWORD()
            if not readfile(h,buf,want,ctypes.byref(got),None) or not got.value or got.value>want:
                raise Refused("READ_FAILED")
            chunk=buf.raw[:got.value];checksum.update(chunk);total+=got.value
            if keep:data.extend(chunk)
        return (bytes(data) if keep else None),checksum.hexdigest().upper()
    try:
        root_h,root_i=open_checked(drive,False)
        pathpart=drive
        for part in parts[:-1]:
            pathpart=pathpart.rstrip("\\")+"\\"+part
            _,i=open_checked(pathpart,False)
            if i.volume!=root_i.volume:raise Refused("VOLUME_CHANGED")
        h,initial=open_checked(path,True)
        if initial.volume!=root_i.volume:raise Refused("VOLUME_CHANGED")
        size=(initial.size_hi<<32)|initial.size_lo
        data,before=read_exact(h,size,capture)
        if before!=expected:raise Refused("INPUT_SHA256_MISMATCH")
        if identity(info(h))!=identity(initial):raise Refused("INPUT_CHANGED")
        def unchanged():
            return identity(info(h))==identity(initial) and read_exact(h,size,False)[1]==before
        yield data,before,unchanged
    finally:
        for h in reversed(handles):close(h)

def pairs(items):
    obj={}
    for key,value in items:
        if key in obj:raise Refused("DUPLICATE_JSON_KEY")
        if key.casefold()=="uri":raise Refused("URI_FIELD_REFUSED")
        obj[key]=value
    return obj
def finite(value):
    x=float(value)
    if not math.isfinite(x):raise Refused("NONFINITE_JSON")
    return x
def preflight(data):
    if not 20<=len(data)<=MAX_INPUT or len(data)%4:raise Refused("GLB_SIZE_OR_ALIGNMENT")
    magic,version,total,jlen,jtype=struct.unpack_from("<4sIII4s",data)
    if magic!=b"glTF" or version!=2 or total!=len(data):raise Refused("GLB_HEADER")
    if jtype!=b"JSON" or not 4<=jlen<=MAX_JSON or jlen%4 or 20+jlen>len(data):
        raise Refused("GLB_JSON_CHUNK")
    end=20+jlen
    try:
        obj=json.loads(data[20:end].decode("utf-8","strict"),object_pairs_hook=pairs,
            parse_float=finite,parse_constant=lambda _ : (_ for _ in ()).throw(Refused("NONFINITE_JSON")))
    except (ValueError,UnicodeError,RecursionError):raise Refused("GLB_JSON_INVALID") from None
    if not isinstance(obj,dict):raise Refused("GLB_JSON_OBJECT_REQUIRED")
    if end==len(data):return
    if end+8>len(data):raise Refused("GLB_BIN_HEADER")
    blen,btype=struct.unpack_from("<I4s",data,end)
    if btype!=b"BIN\x00" or blen%4 or end+8+blen!=len(data):
        raise Refused("GLB_BIN_LENGTH_OR_EXTRA_CHUNKS")
@contextmanager
def empty_runtime():
    # Remove only empty, explicitly verified scratch directories; never
    # recursively delete anything written unexpectedly by a child.
    scratch=Path(tempfile.mkdtemp(prefix="runtime-",dir=ROOT))
    if scratch.resolve().parent!=ROOT.resolve():
        raise Failed("RUNTIME_TEMP_PATH")
    try:
        for n in ("AppData","LocalAppData","Temp"):(scratch/n).mkdir()
        yield scratch
    finally:
        if scratch.resolve().parent!=ROOT.resolve():
            raise Failed("RUNTIME_TEMP_PATH")
        try:
            for n in ("AppData","LocalAppData","Temp"):(scratch/n).rmdir()
            scratch.rmdir()
        except OSError:
            raise Failed("RUNTIME_TEMP_NOT_EMPTY") from None

@contextmanager
def held_runtime_pins():
    # Each runtime file, including the executable, is verified via the
    # same ordinary held-handle check before reading any of its bytes.
    # Hash streams rather than allocating a 100 MiB executable copy.
    with ExitStack() as locks:
        rechecks=[]
        try:
            for runtime_path,pin in PINS.items():
                _,_,verify=locks.enter_context(held_input(str(runtime_path),pin,
                    require_glb=False,max_bytes=MAX_NODE if runtime_path==NODE else MAX_JSON,capture=False))
                rechecks.append(verify)
        except Refused as e:
            raise Failed("RUNTIME_PIN_"+str(e)) from None
        yield rechecks

def collect_child(p,data,timeout=TIMEOUT,join_grace=2):
    # Raw pipes (bufsize=0) have no Python buffered-reader lock.
    # Each worker owns its pipe; main never closes a live worker's pipe.
    out=[bytearray(),bytearray()];lock=threading.Lock();errors=[];done=[False]*3
    limit=False;timedout=False;reap_error=False
    def stop():
        try:p.kill()
        except OSError:pass
    def fail(reason):
        with lock:errors.append(reason)
        stop()
    def drain(i,stream):
        nonlocal limit
        try:
            while True:
                chunk=stream.read(4096)
                if chunk==b"":break
                if not isinstance(chunk,bytes):raise OSError("incomplete read")
                with lock:
                    remaining=MAX_OUTPUT-sum(map(len,out))
                    out[i].extend(chunk[:max(0,remaining)])
                    if len(chunk)>remaining:limit=True
                if limit:
                    stop();return
            stream.close()
            with lock:done[i]=True
        except Exception:
            fail("VALIDATOR_READER_FAILED")
            try:stream.close()
            except Exception:pass
    def send():
        try:
            view=memoryview(data);sent=0
            while sent<len(view):
                n=p.stdin.write(view[sent:sent+65536])
                if type(n) is not int or not 0<n<=min(65536,len(view)-sent):
                    raise OSError("incomplete write")
                sent+=n
            p.stdin.close()
            with lock:done[2]=True
        except Exception:
            fail("VALIDATOR_WRITER_FAILED")
            try:p.stdin.close()
            except Exception:pass
    threads=[threading.Thread(target=drain,args=(i,stream),daemon=True)
             for i,stream in enumerate((p.stdout,p.stderr))]
    threads.append(threading.Thread(target=send,daemon=True))
    launched=[]
    try:
        for t in threads:t.start();launched.append(t)
        try:p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:timedout=True;stop()
    except Exception:
        fail("VALIDATOR_WORKER_START_OR_WAIT_FAILED")
    finally:
        # Always reap this exact child. Descendant pipe inheritance is not
        # guaranteed absent at OS level; incomplete streams fail closed.
        try:p.wait(timeout=join_grace)
        except (OSError,subprocess.TimeoutExpired):
            stop()
            try:p.wait(timeout=join_grace)
            except (OSError,subprocess.TimeoutExpired):reap_error=True
        deadline=time.monotonic()+join_grace
        for t in launched:t.join(timeout=max(0,deadline-time.monotonic()))
        # Unstarted workers have no stream owner; safe to close those only.
        for i,stream in enumerate((p.stdout,p.stderr,p.stdin)):
            if threads[i] not in launched:
                try:stream.close()
                except Exception:pass
    if reap_error:raise Failed("VALIDATOR_REAP_FAILED")
    if timedout:raise Failed("VALIDATOR_TIMEOUT")
    if limit:raise Failed("VALIDATOR_OUTPUT_LIMIT")
    if any(t.is_alive() for t in launched):raise Failed("VALIDATOR_PIPE_INCOMPLETE")
    if errors:raise Failed(errors[0])
    if not all(done):raise Failed("VALIDATOR_PIPE_INCOMPLETE")
    if p.returncode!=0:raise Failed("VALIDATOR_PROCESS_FAILED")
    try:return json.loads(out[0].decode("utf-8","strict"))
    except (ValueError,UnicodeError,RecursionError):raise Failed("VALIDATOR_REPORT_INVALID") from None

def run_child(data,on_started):
    args=[str(NODE),"--permission","--max-old-space-size=128"]
    for p in [ROOT/"validator-child.mjs",ROOT/"package/package.json",ROOT/"package/module.mjs",ROOT/"package/gltf_validator.dart.js"]:
        args.append("--allow-fs-read="+str(p))
    args.append(str(ROOT/"validator-child.mjs"))
    # Prefer a versioned scratch location under the capsule, not live home.
    # Only this isolated ephemeral child directory is removed by Python.
    with empty_runtime() as scratch:
        env={"SystemRoot":os.environ["SystemRoot"],"WINDIR":os.environ["WINDIR"],
            "TEMP":str(scratch/"Temp"),"TMP":str(scratch/"Temp"),"HOME":str(scratch),
            "USERPROFILE":str(scratch),"APPDATA":str(scratch/"AppData"),
            "LOCALAPPDATA":str(scratch/"LocalAppData"),"PATH":str(NODE.parent),"NO_COLOR":"1"}
        p=subprocess.Popen(args,cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,bufsize=0,creationflags=subprocess.CREATE_NO_WINDOW)
        on_started()
        return collect_child(p,data)
def score(obj):
    try:
        if obj["validatorVersion"]!="2.0.0-dev.3.10":raise Failed("VALIDATOR_VERSION")
        r=obj["report"];i=r["issues"]
        names=("numErrors","numWarnings","numInfos","numHints")
        counts=[i[n] for n in names]
        if any(type(n) is not int or not 0<=n<=1000000 for n in counts) or type(i["truncated"]) is not bool:
            raise Failed("VALIDATOR_REPORT_INVALID")
        messages=i["messages"]
        if not isinstance(messages,list) or len(messages)>MAX_ISSUES:raise Failed("VALIDATOR_REPORT_INVALID")
        by_severity=[0,0,0,0];safe=[]
        for m in messages:
            severity=m["severity"];code=m["code"]
            if type(severity) is not int or not 0<=severity<=3 or not isinstance(code,str) or not re.fullmatch(r"[A-Z0-9_]{1,128}",code):
                raise Failed("VALIDATOR_REPORT_INVALID")
            by_severity[severity]+=1
            # Explicit local report only, bound and escape diagnostic strings.
            text=m.get("message","");pointer=m.get("pointer","")
            if not isinstance(text,str) or not isinstance(pointer,str):raise Failed("VALIDATOR_REPORT_INVALID")
            entry={"code":code,"severity":severity,"message":text[:512],"pointer":pointer[:256]}
            if type(m.get("offset")) is int:entry["offset"]=m["offset"]
            safe.append(entry)
        if not i["truncated"] and counts!=by_severity:raise Failed("VALIDATOR_REPORT_INVALID")
        if any(x>y for x,y in zip(by_severity,counts)):raise Failed("VALIDATOR_REPORT_INVALID")
        status="invalid" if counts[0] else "review-required" if counts[1] or i["truncated"] else "valid"
        fields={k:r.get("info",{}).get(k) for k in ("totalVertexCount","totalTriangleCount","materialCount","animationCount","hasSkins","hasTextures")}
        if any(v is not None and type(v) not in (int,bool) for v in fields.values()):raise Failed("VALIDATOR_REPORT_INVALID")
        return status,dict(zip(names,counts)),i["truncated"],safe,fields
    except (KeyError,TypeError,AttributeError):raise Failed("VALIDATOR_REPORT_INVALID") from None
def main():
    parser=Parser(description=__doc__)
    parser.add_argument("--input",required=True);parser.add_argument("--sha256",required=True)
    started=False
    try:
        args=parser.parse_args()
        if not HEX.fullmatch(args.sha256):raise Refused("SHA256_REQUIRED")
        with held_input(args.input,args.sha256.upper()) as (data,before,unchanged):
            preflight(data)
            def mark_started():
                nonlocal started
                started=True
            with held_runtime_pins() as runtime_rechecks:
                try:obj=run_child(data,mark_started)
                finally:
                    if not unchanged():raise Refused("INPUT_CHANGED") from None
                    try:
                        if not all(verify() for verify in runtime_rechecks):raise Failed("RUNTIME_CHANGED")
                    except Refused:
                        raise Failed("RUNTIME_CHANGED") from None
            status,counts,truncated,messages,fields=score(obj)
            print(json.dumps({"status":status,"validator":"2.0.0-dev.3.10","input_sha256":before,
                "input_bytes":len(data),"input_unchanged":True,"validator_process_started":True,
                "external_callback_configured":False,"issues":counts,"truncated":truncated,"messages":messages,
                "asset_stats":fields},ensure_ascii=True,separators=(",",":")))
            return {"valid":0,"invalid":1,"review-required":3}[status]
    except Refused as e:
        print(json.dumps({"status":"refused","reason":str(e),"validator_process_started":started,"external_callback_configured":False}))
        return 2
    except (Failed,OSError,RuntimeError) as e:
        print(json.dumps({"status":"failed","reason":str(e) if isinstance(e,Failed) else "LOCAL_RUNTIME_IO","validator_process_started":started,"external_callback_configured":False}))
        return 4
if __name__=="__main__":raise SystemExit(main())



