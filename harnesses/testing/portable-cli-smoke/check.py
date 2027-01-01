#!/usr/bin/env python3
"""Fixed synthetic qualification of five explicitly reviewed portable CLIs."""
import argparse
import csv
import hashlib
import io
import json
import os
import platform
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import threading
import time
import zlib

# Exact reviewed Windows x64 release executables only; no caller-controlled
# extension of this roster. Source/release provenance is documented separately.
REVIEWED = {
    "duckdb": ("2.0.1", "b2b1e558a07c2a5978d01b52b1738b1573019b79b701e497a1a11631324cd924"),
    "rumdl": ("0.5.0", "5c58407ccbe9dc97481087052a37302ba252280dfb01caae606243700ba50923"),
    "fq": ("0.18.0", "a1c9b2076844cecb86233c5a202179676d636753377bf6a9ff17dac6b7b140cf"),
    "oxipng": ("10.2.1", "35ae3980ab831af64f4aecc98f69b81bfa146fa750a61d17ebbb12520128cbc8"),
    "stylua": ("2.7.0", "63fdde17f1f1d8bf15787d3b428087777def5d26c6389518451bcfc37655d102"),
}
TOOLS = tuple(REVIEWED)
MAX_BINARY = 128 * 1024 * 1024
MAX_FILE = 2 * 1024 * 1024
MAX_OUTPUT = 64 * 1024
DEADLINE = 25
REPARSE = 0x400


class Held(Exception):
    """An input, process, or result failed the fixed harness contract."""


def require(condition, detail):
    if not condition:
        raise Held(detail)


def ordinary_path(p, *, directory=False):
    p = Path(p)
    require(p.is_absolute() and ".." not in p.parts, "absolute ordinary path required")
    for q in reversed((p, *p.parents)):
        s = q.lstat()
        require(not stat.S_ISLNK(s.st_mode) and not getattr(s, "st_file_attributes", 0) & REPARSE,
                "link or reparse path refused")
        if q != p or directory:
            require(stat.S_ISDIR(s.st_mode), "directory required")
        else:
            require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, "single-link regular file required")
    return p


def digest(p, cap=MAX_FILE):
    p = ordinary_path(p)
    s = p.stat()
    require(s.st_size <= cap, "file size bound")
    h = hashlib.sha256()
    count = 0
    with p.open("rb") as f:
        v = os.fstat(f.fileno())
        require(stat.S_ISREG(v.st_mode) and v.st_nlink == 1 and not getattr(v,"st_file_attributes",0)&REPARSE, "held file type differs")
        require((v.st_dev, v.st_ino, v.st_size) == (s.st_dev, s.st_ino, s.st_size), "file changed")
        for b in iter(lambda: f.read(65536), b""):
            count += len(b)
            require(count <= cap, "file grew past bound")
            h.update(b)
        end = os.fstat(f.fileno())
        require(stat.S_ISREG(end.st_mode) and end.st_nlink == 1 and not getattr(end,"st_file_attributes",0)&REPARSE, "held file type changed")
    a = ordinary_path(p).stat()
    require(count == s.st_size and (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns) ==
            (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) and
            (end.st_size, end.st_mtime_ns) == (s.st_size, s.st_mtime_ns), "file changed")
    return h.hexdigest()


def executable(tool, path, sha):
    require(tool in REVIEWED, "unsupported tool")
    require(isinstance(sha, str) and re.fullmatch(r"[0-9a-fA-F]{64}", sha), "invalid SHA-256 pin")
    require(sha.lower() == REVIEWED[tool][1], "unreviewed executable identity")
    p = ordinary_path(path)
    require(p.suffix.lower() == ".exe", "Windows executable required")
    require(digest(p, MAX_BINARY) == sha.lower(), "binary SHA-256 mismatch")
    return p


def fresh_scratch(path):
    p = Path(path)
    require(p.is_absolute() and ".." not in p.parts and not os.path.lexists(p), "new scratch path required")
    ordinary_path(p.parent, directory=True)
    p.mkdir()
    return p


def put(p, b):
    require(len(b) <= MAX_FILE, "fixture bound")
    with p.open("xb") as f:
        f.write(b)


def snapshot(root):
    rows = {}
    def refuse_walk(_error):
        raise Held("scratch enumeration unavailable")
    for base, dirs, files in os.walk(root, followlinks=False, onerror=refuse_walk):
        for name in dirs:
            p = ordinary_path(Path(base) / name, directory=True)
            require(len(rows) < 100, "unexpected scratch entries")
            rows[p.relative_to(root).as_posix()+"/"] = "directory"
        for name in files:
            p = Path(base) / name
            key = p.relative_to(root).as_posix()
            require(len(rows) < 100, "unexpected scratch entries")
            rows[key] = digest(p)
    return rows


def private_env(root):
    home = root / "home"
    home.mkdir()
    tmp = root / "temp"
    tmp.mkdir()
    env = {k.upper(): v for k, v in os.environ.items()
           if k.upper() in ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC")}
    env.update(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home), LOCALAPPDATA=str(home),
               TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp), NO_COLOR="1",
               NO_DECODE_PROGRESS="1", GOMAXPROCS="1", DUCKDB_AGENT_MODE="0")
    env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32") if os.name == "nt" else "/usr/bin:/bin"
    return env


def run_fixed(exe, args, *, cwd, env, stdin_path=None, deadline=DEADLINE, cap=MAX_OUTPUT):
    """Bound own root invocation and its collected output, not a descendant sandbox."""
    require(0 < deadline <= DEADLINE and 0 < cap <= MAX_OUTPUT, "invalid process limits")
    stream = None if stdin_path is None else stdin_path.open("rb")
    out = [bytearray(), bytearray()]
    overflow = threading.Event()
    failure = threading.Event()
    lock = threading.Lock()
    p = None
    start = time.monotonic()
    try:
        p = subprocess.Popen([str(exe), *args], cwd=cwd, env=env, shell=False,
                             stdin=stream or subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        def collect(src, dest):
            try:
                while True:
                    b = src.read1(4096)
                    if not b:
                        return
                    with lock:
                        free = cap - sum(map(len, out))
                        if len(b) > free:
                            dest.extend(b[:free])
                            overflow.set()
                            return
                        dest.extend(b)
            except OSError:
                failure.set()
            finally:
                src.close()
        readers = [threading.Thread(target=collect, args=(src, dest), daemon=True)
                   for src, dest in zip((p.stdout, p.stderr), out)]
        for t in readers:
            t.start()
        while p.poll() is None and not overflow.is_set() and not failure.is_set() and time.monotonic()-start < deadline:
            time.sleep(.01)
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
            for t in readers:
                t.join(.25)
            raise Held("process deadline or output bound exceeded")
        for t in readers:
            t.join(max(0, deadline - (time.monotonic()-start)))
        require(not any(t.is_alive() for t in readers), "output streams did not close")
        require(not overflow.is_set() and not failure.is_set(), "output cap or collection failure")
        return p.returncode, bytes(out[0]), bytes(out[1]), round((time.monotonic()-start)*1000)
    finally:
        if stream is not None:
            stream.close()
        if p is not None and p.poll() is None:
            p.kill()
            p.wait(timeout=5)


def png_chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload))


def rgba_png(bad_crc=False):
    raw = b"\x00\x7f\x33\x11\x80"
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0)
    idat = png_chunk(b"IDAT", zlib.compress(raw))
    if bad_crc:
        idat = idat[:-1] + bytes([idat[-1] ^ 1])
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + idat + png_chunk(b"IEND", b"")


def png_metadata(data):
    require(data[:8] == b"\x89PNG\r\n\x1a\n", "bad PNG signature")
    pos = 8
    chunks = []
    bad = []
    while pos < len(data):
        require(pos+12 <= len(data), "truncated chunk")
        n = struct.unpack_from(">I", data, pos)[0]
        require(pos+12+n <= len(data), "truncated chunk")
        kind = data[pos+4:pos+8].decode("ascii")
        stored = struct.unpack_from(">I", data, pos+8+n)[0]
        if stored != zlib.crc32(data[pos+4:pos+8+n]):
            bad.append(kind)
        chunks.append({"type":kind, "length":n, "crc":stored})
        pos += 12+n
    return {"chunks":chunks, "width":struct.unpack_from(">I",data,16)[0],
            "height":struct.unpack_from(">I",data,20)[0]}, bad


def fixtures(tool, root, call):
    expected_new = set()
    # All paths below are generated, not user-controlled data.
    if tool == "duckdb":
        data = root / "data"
        data.mkdir()
        put(data/"input.csv", b"name,value\nalpha,2\nbeta,3\n")
        put(data/"input.json", b'[{"name":"alpha","value":2},{"name":"beta","value":3}]')
        put(root/"outside.csv", b"name,value\noutside,99\n")
        put(root/"empty-init.sql", b"")
        def sqlpath(p):
            return p.as_posix().replace("'", "''")
        pre = ("SET threads=1; SET memory_limit='128MB'; SET autoinstall_known_extensions=false;"
               "SET autoload_known_extensions=false; SET allow_community_extensions=false;"
               f"SET allowed_directories=['{sqlpath(data)}/']; SET enable_external_access=false;"
               "SET lock_configuration=true;\n")
        argv = ["-batch","-bail","-csv","-header","-init",str(root/"empty-init.sql"),":memory:"]
        sql = pre + f"""CREATE TABLE sample AS SELECT * FROM read_csv('{sqlpath(data/'input.csv')}');
COPY sample TO '{sqlpath(data/'output.parquet')}' (FORMAT PARQUET);
SELECT (SELECT SUM(value) FROM sample), (SELECT SUM(value) FROM read_json_auto('{sqlpath(data/'input.json')}')),
 (SELECT SUM(value) FROM read_parquet('{sqlpath(data/'output.parquet')}')), current_setting('enable_external_access'),
 current_setting('autoload_known_extensions'),current_setting('autoinstall_known_extensions'),
 current_setting('allow_community_extensions'),current_setting('allow_unsigned_extensions'),current_setting('lock_configuration');"""
        for label, query, ok in [("sql",sql,True),("outside",pre+f"SELECT * FROM read_csv('{sqlpath(root/'outside.csv')}');",False),
                                 ("locked",pre+"SET enable_external_access=true;",False)]:
            p = root/(label+".sql")
            put(p,query.encode())
            code,stdout,stderr = call(label,argv,stdin_path=p,allowed_new={"data/output.parquet"} if ok else set())
            if ok:
                rows = list(csv.reader(io.StringIO(stdout.decode())))
                require(code==0 and len(rows)==2 and rows[1]==["5","5","5","false","false","false","false","false","true"],"SQL result differs")
                parquet=data/"output.parquet"
                require(ordinary_path(parquet).stat().st_size<=MAX_FILE and parquet.read_bytes()[:4]==b"PAR1","Parquet marker absent")
                expected_new.add("data/output.parquet")
            else:
                require(code!=0 and any(w in stderr.lower() for w in (b"disabled",b"permission",b"locked",b"cannot",b"not possible")), "guard refusal absent")
    elif tool == "rumdl":
        cases={"valid.md":b"# Heading\n\nA valid sentence.\n","invalid.md":b"# Heading\n\n### Skipped level\n\nA trailing space. \n",
               "fenced.md":b"# Code fence\n\n```text\nINERT EXAMPLE ONLY\n```\n"}
        for name,b in cases.items():put(root/name,b)
        argv=["check","--no-config","--no-code-block-tools","--no-cache","--output-format","json","--enable","MD001,MD009,MD040"]
        for label,name,want in [("valid","valid.md",0),("invalid","invalid.md",1),("fenced","fenced.md",0),("missing","missing.md",None)]:
            code,stdout,_=call(label,argv+[str(root/name)])
            require(code==want if want is not None else code!=0,"Markdown status differs")
            if label=="invalid":require(b"MD001" in stdout and b"MD009" in stdout,"diagnostics absent")
    elif tool == "fq":
        query="from_png | {chunks: [.chunks[] | {type,length,crc}],width:.chunks[0].width,height:.chunks[0].height}"
        for bad in (False,True):
            name="bad-crc.png" if bad else "valid.png"; raw=rgba_png(bad)
            put(root/name,raw)
            want, corrupt=png_metadata(raw)
            code,stdout,_=call(name,["-c","-V","-d","bytes",query,str(root/name)])
            require(code==0 and json.loads(stdout)==want and corrupt==(["IDAT"] if bad else []),"PNG projection differs")
        typed={"quantity":3,"enabled":True,"note":None,"array":[1,"2"]}
        put(root/"typed.json",json.dumps(typed).encode())
        put(root/"truncated.json",b'{"a":')
        for name in ("typed","truncated"):
            code,stdout,_=call(name,["-c","-d","bytes","tostring | fromjson",str(root/(name+".json"))])
            require(code==0 and json.loads(stdout)==typed if name=="typed" else code!=0,"JSON projection differs")
    elif tool == "oxipng":
        try:
            from PIL import Image, PngImagePlugin
        except ImportError as exc:
            raise Held("Pillow required for independent decoded pixel comparison") from exc
        rgba=Image.new("RGBA",(64,32));rgba.putdata([((x*13)%256,(y*17)%256,((x+y)*23)%256,[0,64,128,255][(x//8+y//8)%4]) for y in range(32) for x in range(64)])
        pal=Image.new("P",(32,32));pal.putpalette([v for i in range(256) for v in (i,i*3%256,i*7%256)])
        pal.putdata([(x//4+y//4)%8 for y in range(32) for x in range(32)])
        meta=PngImagePlugin.PngInfo();meta.add_text("Description","Synthetic fixture")
        rgba.save(root/"rgba.png",compress_level=0,pnginfo=meta)
        pal.save(root/"palette.png",compress_level=0,transparency=bytes([0,64,128,192,255,255,0,255]),pnginfo=meta)
        for name in ("rgba","palette"):
            a=root/(name+".png");b=root/(name+"-optimized.png")
            code,_,_=call(name,["-o","2","--threads","1","--timeout","5","--out",str(b),str(a)],allowed_new={b.name})
            require(code==0 and ordinary_path(b).stat().st_size<=MAX_FILE,"optimization failed")
            with Image.open(a) as ia,Image.open(b) as ib:
                require(ia.size==ib.size and ia.convert("RGBA").tobytes()==ib.convert("RGBA").tobytes()
                        and ia.info.get("Description")==ib.info.get("Description")=="Synthetic fixture","pixel or test metadata changed")
            expected_new.add(b.name)
    elif tool == "stylua":
        files={"reviewed.stylua.toml":b'syntax = "Lua51"\nindent_type = "Spaces"\nindent_width = 4\nline_endings = "Unix"\ncolumn_width = 120\n[sort_requires]\nenabled = false\n',
               "valid.lua":b"local x = 1\nreturn x\n","unformatted.lua":b"local  x=1\nreturn x\n",
               "broken.lua":b"local x =\n","newer.lua":b"local x = 5 // 2\nreturn x\n"}
        for name,b in files.items():put(root/name,b)
        argv=["--check","--verify","--config-path",str(root/"reviewed.stylua.toml"),"--no-editorconfig","--syntax","Lua51","--num-threads","1","--output-format","unified"]
        for name,want in [("valid",0),("unformatted",1),("broken",2),("newer",2),("missing",2)]:
            code,stdout,_=call(name,argv+[str(root/(name+".lua"))])
            require(code==want,"Lua formatter status differs")
            if name=="unformatted":require(b"local x = 1" in stdout,"expected formatting proposal absent")
    else:
        raise Held("unsupported tool")
    return expected_new


def qualify(tool, exe, pin, scratch):
    require(tool in TOOLS,"unsupported tool")
    require(os.name=="nt" and platform.machine().upper() in ("AMD64","X86_64")
            and struct.calcsize("P")==8 and sys.getwindowsversion().build>=22000,
            "runtime supported only on Windows 11 x64")
    exe=executable(tool,exe,pin)
    root=fresh_scratch(scratch)
    env=private_env(root)
    calls=[]
    initial={}
    produced=set()
    def call(label,args,stdin_path=None,allowed_new=None):
        before=snapshot(root)
        for k,v in before.items():
            if k not in initial and k not in produced:
                initial[k]=v
        code,stdout,stderr,elapsed=run_fixed(exe,args,cwd=root,env=env,stdin_path=stdin_path)
        after=snapshot(root)
        require(all(after.get(k)==v for k,v in before.items()),"existing scratch bytes changed")
        new_keys=set(after)-set(before)
        require(new_keys==(allowed_new or set()),"unexpected scratch addition")
        produced.update(new_keys)
        calls.append({"case":label,"exit":code,"elapsed_ms":elapsed,"stdout_bytes":len(stdout),"stderr_bytes":len(stderr)})
        return code,stdout,stderr
    expected=fixtures(tool,root,call)
    after=snapshot(root)
    require(set(after)-set(initial)==expected and produced==expected and all(after.get(k)==v for k,v in initial.items()),"unexpected scratch writes or input changes")
    require(digest(exe,MAX_BINARY)==pin.lower(),"binary changed")
    report={"status":"passed","tool":tool,"binary_sha256":pin.lower(),"reviewed_version":REVIEWED[tool][0],"cases":calls,
            "synthetic_input_hashes":initial,"synthetic_output_hashes":{k:after[k] for k in sorted(expected)},
            "limits":"fixed synthetic cases only; no whole-process-tree, network isolation, universal safety or compatibility claim"}
    put(root/"report.json",(json.dumps(report,indent=2)+"\n").encode())
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool",required=True,choices=TOOLS)
    parser.add_argument("--exe",required=True,type=Path)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--scratch",required=True,type=Path)
    a=parser.parse_args(argv)
    try:
        r=qualify(a.tool,a.exe,a.sha256,a.scratch)
        print(f"{r['tool']}: {len(r['cases'])} fixed synthetic cases passed")
        return 0
    except Held as exc:
        print(f"HELD: {exc}",file=sys.stderr)
        return 1
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print(f"HELD: {type(exc).__name__}",file=sys.stderr)
        return 1


if __name__=="__main__":
    raise SystemExit(main())