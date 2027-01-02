# SPDX-License-Identifier: MIT
"""Synthetic, read-only CLI protocol checks; not a sandbox or release gate."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import threading
import time

MAX_OUTPUT = 512 * 1024
MAX_FILE = 128 * 1024
MAX_TOTAL = 1024 * 1024
MAX_ENTRIES = 128
MAX_DEPTH = 12
TIMEOUT = 30
PIN = re.compile(r"[0-9a-f]{64}\Z")
class Hold(RuntimeError):
    pass

def require(condition, code):
    if not condition:
        raise Hold(code)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def metadata(path):
    m = path.lstat()
    require(not stat.S_ISLNK(m.st_mode) and not (getattr(m, "st_file_attributes", 0) & 0x400), "LINK_OR_REPARSE")
    return m

def safe_absolute(path):
    require(path.is_absolute() and path.parent != path and all(part not in ("..", ".") for part in path.parts), "ROOT_PATH")
    # Check each ancestor before opening descendants. Windows syntactic drive
    # form only; actual mapped-drive locality and concurrent pivots need an OS guard.
    if os.name == "nt":
        require(re.fullmatch(r"[A-Za-z]:", path.drive) is not None, "DRIVE_SYNTAX")
    for p in reversed((path, *path.parents)):
        metadata(p)
    require(path.resolve(strict=True) == path, "NONCANONICAL_PATH")
    return path

def checked_bytes(path, maximum):
    before = metadata(path)
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= maximum, "FILE_KIND_OR_BUDGET")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as f:
        opened = os.fstat(f.fileno())
        require(stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1 and (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) == (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns), "FILE_CHANGED")
        data = f.read(maximum + 1)
        end = os.fstat(f.fileno())
    after = metadata(path)
    require(len(data) <= maximum and len(data) == before.st_size and (end.st_dev,end.st_ino,end.st_size,end.st_mtime_ns) == (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns) == (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns), "FILE_CHANGED")
    return data

def pin_binary(exe, expected):
    require(isinstance(expected, str) and PIN.fullmatch(expected) is not None, "PIN_FORMAT")
    safe_absolute(exe)
    # Allow ordinary installed binaries over the fixture limit; stream bounded.
    before = metadata(exe)
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= 256*1024*1024, "EXECUTABLE_KIND_OR_BUDGET")
    h = hashlib.sha256()
    with exe.open("rb") as f:
        opened = os.fstat(f.fileno())
        require((opened.st_dev,opened.st_ino,opened.st_size,opened.st_mtime_ns)==(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns), "EXECUTABLE_CHANGED")
        count=0
        while True:
            block=f.read(1024*1024)
            if not block: break
            count+=len(block); require(count<=before.st_size, "EXECUTABLE_CHANGED"); h.update(block)
        end=os.fstat(f.fileno())
    after=metadata(exe)
    require(count==before.st_size and (end.st_dev,end.st_ino,end.st_size,end.st_mtime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns)==(before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns), "EXECUTABLE_CHANGED")
    require(h.hexdigest()==expected, "PIN_MISMATCH")

def json_strict(data):
    def unique(items):
        out={}
        for k,v in items:
            require(k not in out, "DUPLICATE_JSON_KEY")
            out[k]=v
        return out
    def invalid_constant(_):
        raise Hold("NONFINITE_JSON")
    require(len(data) <= MAX_OUTPUT, "OUTPUT_BUDGET")
    try:
        return json.loads(data.decode("utf-8",errors="strict"),object_pairs_hook=unique,parse_constant=invalid_constant)
    except (ValueError,UnicodeError,RecursionError) as e:
        raise Hold("INVALID_JSON") from e

def require_dict(value, code):
    require(isinstance(value,dict),code)
    return value

def require_key(d,k,code):
    require(k in d,code)
    return d[k]

def run_bounded(exe, expected, root, args):
    """Trusted process only. Direct child kill on limit; external job isolation required for hostile programs."""
    pin_binary(exe,expected)
    safe_absolute(root)
    # No user-defined command or shell. Only fixed protocol adapter arguments.
    p=subprocess.Popen([str(exe),"--root",str(root),"--json",*args],cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,shell=False)
    overflow=threading.Event(); io_error=threading.Event(); buffers=[bytearray(),bytearray()]
    def reader(stream,buf):
        try:
            while True:
                block=stream.read(4096)
                if not block: return
                if len(buf)+len(block)>MAX_OUTPUT:
                    overflow.set(); return
                buf.extend(block)
        except OSError:
            io_error.set()
    threads=[threading.Thread(target=reader,args=(stream,buf),daemon=True) for stream,buf in zip((p.stdout,p.stderr),buffers)]
    for thread in threads: thread.start()
    deadline=time.monotonic()+TIMEOUT
    failure=None
    while p.poll() is None or any(t.is_alive() for t in threads):
        if overflow.is_set(): failure="OUTPUT_BUDGET";break
        if io_error.is_set(): failure="PROCESS_IO";break
        if time.monotonic()>deadline: failure="PROCESS_TIMEOUT";break
        time.sleep(.01)
    if failure:
        if p.poll() is None: p.kill()
        try: p.wait(timeout=2)
        except subprocess.TimeoutExpired: pass
        # Do not wait forever on a descendant which retained a pipe handle.
        raise Hold(failure)
    for t in threads: t.join(timeout=.1)
    p.stdout.close();p.stderr.close()
    require(not overflow.is_set(), "OUTPUT_BUDGET")
    require(not io_error.is_set(), "PROCESS_IO")
    pin_binary(exe,expected)
    require(not buffers[1], "UNEXPECTED_STDERR")
    return p.returncode,json_strict(bytes(buffers[0]))

def roster(root):
    safe_absolute(root)
    stack=[(root,0)]; result={}; total=0
    while stack:
        folder,depth=stack.pop(); require(depth<=MAX_DEPTH,"DEPTH_BUDGET")
        safe_absolute(folder)
        with os.scandir(folder) as entries:
            for e in entries:
                path=Path(e.path); m=metadata(path)
                key=path.relative_to(root).as_posix()
                require(key not in result and len(result)<MAX_ENTRIES,"ENTRY_BUDGET")
                if stat.S_ISDIR(m.st_mode):
                    result[key]="dir";stack.append((path,depth+1))
                elif stat.S_ISREG(m.st_mode):
                    safe_absolute(path); data=checked_bytes(path,MAX_FILE);total+=len(data)
                    require(total<=MAX_TOTAL,"BYTE_BUDGET");result[key]="sha256:"+digest(data)
                else: raise Hold("UNSUPPORTED_ENTRY")
    return result

def write(root,path,value):
    f=root/path;f.parent.mkdir(parents=True,exist_ok=True);safe_absolute(f.parent)
    raw=value.encode("utf-8") if isinstance(value,str) else (json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
    with f.open("xb") as out:out.write(raw)
    return digest(raw)

def fixture(root):
    record="records/example.json"; stage="stages/01-check/CONTEXT.md"; skill="reference/skills/current/SKILL.md"
    rh=write(root,record,{"schema":1,"record_id":"EXAMPLE-001","revision":"rev1","build":"compiled","artifact":"copy_verified","runtime":"not_run","public_ready":False,"synthetic":True})
    write(root,"AGENTS.md","# Identity\n[Workspace](CONTEXT.md)\n")
    write(root,"CONTEXT.md","# Routing\n[Active](runs/active.json)\n")
    sh=write(root,stage,f"# Prepare check\n## Inputs\n- {record}\n## Process\n1. Review the receipt. Observation is not permission.\n## Outputs\n- runs/run-1/01-check/output/report.md\n")
    runhash=write(root,"runs/run-1/RUN.md","# Synthetic run\n")
    exact=f"## Planned check\nUse receipt {record} SHA256 {rh}. Propose verification only; release is HOLD.\n"
    skh=write(root,skill,"# Overview\nSynthetic skill.\n"+exact+"## Irrelevant\nDo not return this section.\n")
    stale="reference/skills/stale/SKILL.md"; sth=write(root,stale,"## Planned check\nStale synthetic instruction.\n")
    def entry(id,path,h,rev,required):
        return {"id":id,"icm_schema":1,"name":"Planned check "+id,"description":"Synthetic planned check","os":"windows","path":path,"project":"example","provenance":"verified-local","required":required,"revision":rev,"section":"Planned check","sha256":h,"stage":stage,"status":"approved","whole_folder_bytes":0}
    cat=write(root,"reference/skill-catalog.json",{"skills":[entry("current",skill,skh,"rev1",True),entry("stale",stale,sth,"rev0",False)]})
    write(root,"runs/active.json",{"schema_version":2,"project":"example","run_id":"run-1","run_path":"runs/run-1/RUN.md","run_sha256":runhash,"stage_sha256":sh,"catalog_sha256":cat,"next_stage":stage,"status":"READY","revision":"rev1","required_skill_ids":["current"]})
    write(root,"ICM-WATCH-PREVIEW-SYNTHETIC.md","ICM-WATCH-PREVIEW-SYNTHETIC\n")
    allowed=sorted([k for k,v in roster(root).items() if v!="dir"]+["watch-request.json"])
    write(root,"watch-request.json",{"schema_version":1,"scope":"synthetic_only","workspace_id":"example","policy_sha256":"a"*64,"explicitly_enabled":True,"allowed_files":allowed,"reviewed_manifests":[],"workspace_shape":"record-library"})
    return record,rh,stage,skh,exact

def report(result,status,code):
    exit_code,value=result;require(exit_code==code,"EXIT_CODE")
    value=require_dict(value,"REPORT_SHAPE")
    require(value.get("status")==status,"REPORT_STATUS")
    require(isinstance(value.get("findings"),list),"REPORT_FINDINGS")
    return require_dict(require_key(value,"data","REPORT_DATA"),"REPORT_DATA"),value["findings"]

def check_context(result,expected_hash,expected_text):
    data,_=report(result,"PASS",0)
    selected=require_dict(require_key(data,"selected","SELECTED_MISSING"),"SELECTED_SHAPE")
    require(selected.get("id")=="current" and selected.get("sha256")==expected_hash and selected.get("text")==expected_text,"CONTEXT_MISMATCH")
    rejected=require_key(data,"rejected","REJECTED_MISSING")
    require(isinstance(rejected,list) and any(isinstance(x,dict) and x.get("id")=="stale" and x.get("reason")=="stale revision" for x in rejected),"STALE_NOT_REJECTED")

def check_preview(result,path,expected_hash,wrong=False):
    data,findings=report(result,"HOLD",3)
    require(any(isinstance(x,dict) and x.get("code")=="SYNTHETIC_PREVIEW" and x.get("severity")=="HOLD" for x in findings),"PREVIEW_FINDING")
    preview=require_dict(require_key(data,"preview","PREVIEW_MISSING"),"PREVIEW_SHAPE")
    observed=require_dict(require_key(preview,"observed_status","OBSERVED_MISSING"),"OBSERVED_SHAPE")
    gen=observed.get("generation")
    require(observed.get("current") is True and observed.get("pending") is False and observed.get("paused") is False and type(gen) is int and gen>0 and preview.get("cache_closed") is True,"PREVIEW_STATE")
    results=require_dict(require_key(preview,"results","RESULTS_MISSING"),"RESULTS_SHAPE")
    exact=require_key(results,"exact","EXACT_MISSING")
    if wrong:
        require(exact is None,"WRONG_DIGEST_RETURNED")
    else:
        exact=require_dict(exact,"EXACT_SHAPE")
        require(exact.get("path")==path and exact.get("hash")==expected_hash and exact.get("generation")==gen and exact.get("parse_state")=="ok","RECEIPT_IDENTITY")

def simulated_policy(observation):
    # Pure policy example, never production resource evidence or admission.
    if not isinstance(observation,dict): return "HOLD"
    if set(observation)!={"ready","fresh"} or observation["fresh"] is not True: return "HOLD"
    return "PROPOSE_ONLY" if observation["ready"] is True else "HOLD"

def execute_checks(root,exe,pin,run=run_bounded):
    record,rh,stage,skh,exact=fixture(root); before=roster(root)
    check_context(run(exe,pin,root,["context","--query","Planned check","--project","example","--stage",stage]),skh,exact)
    check_preview(run(exe,pin,root,["cache-preview","--request","watch-request.json","--enable-preview","--path",record,"--sha256",rh]),record,rh)
    wrong="b"*64 if rh!="b"*64 else "c"*64
    check_preview(run(exe,pin,root,["cache-preview","--request","watch-request.json","--enable-preview","--path",record,"--sha256",wrong]),record,wrong,True)
    require(roster(root)==before,"FIXTURE_MUTATED")
    return {"protocol":"icm-preview-v1","scope":"synthetic_only",("actual_cli" if run is run_bounded else "mock_cli"):{"context_pin":"PASS","stale_revision":"PASS","exact_receipt":"PASS","wrong_digest":"PASS","fixture_entries_and_bytes":"PASS"},"simulated_policy":{"ready":simulated_policy({"ready":True,"fresh":True}),"held":simulated_policy({"ready":False,"fresh":True}),"missing":simulated_policy(None)},"production_admission":"NOT_TESTED"}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exe",type=Path,required=True);ap.add_argument("--sha256",required=True)
    ap.add_argument("--fixture-parent",type=Path,required=True,help="Explicit approved existing local test directory, never a live project")
    ap.add_argument("--protocol",choices=["icm-preview-v1"],default="icm-preview-v1")
    ap.add_argument("--keep-fixture",action="store_true",help="Compatibility flag: all synthetic fixtures are now retained; no automatic cleanup")
    a=ap.parse_args();root=None
    try:
        exe=safe_absolute(a.exe);pin=a.sha256.lower();pin_binary(exe,pin)
        parent=safe_absolute(a.fixture_parent);require(parent.is_dir(),"FIXTURE_PARENT")
        root=Path(tempfile.mkdtemp(prefix="cli-contract-",dir=parent))
        result=execute_checks(root,exe,pin)
        print(json.dumps(result,sort_keys=True));return 0
    except Hold as exc:
        print(json.dumps({"scope":"synthetic_only","status":"HOLD","code":str(exc),"production_admission":"NOT_TESTED","fixture_retained":root is not None},sort_keys=True));return 3
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print(json.dumps({"scope":"synthetic_only","status":"HOLD","code":type(exc).__name__,"production_admission":"NOT_TESTED","fixture_retained":root is not None},sort_keys=True));return 3

if __name__=="__main__":
    raise SystemExit(main())
