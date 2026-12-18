# Usage: python tools/testing/test-ctxdrop-mcp-bundle.py --help
import argparse
import hashlib
import json
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import zipfile
from xml.etree import ElementTree as ET

def require(pass_, message):
    if not pass_:
        raise RuntimeError(message)

def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()

p = argparse.ArgumentParser(description="Smoke-test a trusted CtxDrop MCP bundle against synthetic TXT fixtures.")
p.add_argument("bundle", type=Path)
p.add_argument("bundle_sha256")
p.add_argument("exe_sha256")
p.add_argument("scratch", type=Path)
p.add_argument("--version", default="1.1.0", help="Expected version in the bundle manifest")
p.add_argument("--dry-run", action="store_true", help="Verify package identity without writing files or starting the bundled executable")
args = p.parse_args()
require(sha(args.bundle) == args.bundle_sha256, "Bundle hash differs")
if args.dry_run:
    with zipfile.ZipFile(args.bundle) as z:
        require(z.getinfo("manifest.json").file_size <= 65536, "Manifest is too large")
        m = json.loads(z.read("manifest.json"))
        require(m["version"] == args.version, "Wrong MCPB version")
        require(m["server"]["mcp_config"]["args"] == ["mcp"], "Wrong entry point arguments")
        with z.open("server/CtxDrop.exe") as entry:
            require(hashlib.file_digest(entry, "sha256").hexdigest() == args.exe_sha256, "MCP executable differs from trusted hash")
    print("Bundle identity verified. No executable started.")
    raise SystemExit(0)
root = Path(tempfile.mkdtemp(prefix="ctxdrop-mcp-", dir=args.scratch))
server = root / "server"
server.mkdir()
with zipfile.ZipFile(args.bundle) as z:
    m = json.loads(z.read("manifest.json"))
    require(m["version"] == args.version, "Wrong MCPB version")
    require(m["server"]["mcp_config"]["args"] == ["mcp"], "Wrong entry point arguments")
    with z.open("server/CtxDrop.exe") as data, (server / "CtxDrop.exe").open("xb") as dst:
        while chunk := data.read(1 << 20):
            dst.write(chunk)
exe = server / "CtxDrop.exe"
require(sha(exe) == args.exe_sha256, "MCP executable differs from tested MSI")
(server / "CtxDrop.portable").touch()
src = root / "sample.txt"
other = root / "ignore.md"
text = "# [literal](https://example.invalid)\nCaf\u00e9 \U0001f4d8\tend\n\nlast"
before = b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8")
src.write_bytes(before)
other.write_text("# other", encoding="utf-8")
exts = ("md", "rtf", "docx")
for ext in exts:
    (root / ("sample." + ext)).write_bytes(b"existing")
q = queue.Queue()
with (root / "server.stderr").open("wb") as err:
    child = subprocess.Popen(
        [str(exe), "mcp"], cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
        encoding="utf-8"
    )
    def read():
        try:
            for line in child.stdout:
                q.put(json.loads(line))
        except Exception as exc:
            q.put(exc)
        finally:
            q.put(None)
    threading.Thread(target=read, daemon=True).start()
    seq = 0
    def call(method, params=None, notification=False):
        global seq
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notification:
            seq += 1
            msg["id"] = seq
        child.stdin.write(json.dumps(msg) + "\n")
        child.stdin.flush()
        if notification:
            return
        while True:
            reply = q.get(timeout=45)
            require(isinstance(reply, dict), f"Missing structured reply: {str(reply)[:160]}")
            if reply.get("id") == seq:
                require("result" in reply, str(reply)[:300])
                return reply["result"]
    def tool(name, **kwargs):
        payload = call("tools/call", {"name": name, "arguments": kwargs})
        require(not payload.get("isError"), str(payload)[:300])
        return json.loads(payload["content"][0]["text"])
    try:
        call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name":"ctxdrop-release-proof","version":"1.0"}})
        call("notifications/initialized", notification=True)
        files = [str(src), str(other)]
        routes = {a["id"]:a for a in tool("ctxdrop_list_actions", paths=files)["actions"]}
        for ext in exts:
            name = "text.txt." + ext
            require(routes[name]["applies_to"] == [str(src)] and not routes[name]["needs_libreoffice"], name + " availability mismatch")
            result = tool("ctxdrop_run_action", action=name, paths=files)
            out = root / ("sample_2." + ext)
            require(result["ok"] and result["not_applicable"] == [str(other)] and result["outputs"] == [str(out)], str(result)[:300])
            require((root / ("sample." + ext)).read_bytes() == b"existing", "Existing file was overwritten")
            if ext == "md":
                fence = chr(96) * 3
                require(out.read_text(encoding="utf-8") == fence + "\n" + text + "\n" + fence + "\n", "Markdown literal mismatch")
            elif ext == "rtf":
                doc = out.read_text(encoding="ascii")
                require(doc.startswith(r"{\rtf1") and r"\u233?" in doc and r"\tab" in doc and "last" in doc, "RTF Unicode or structure mismatch")
            else:
                ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                with zipfile.ZipFile(out) as z:
                    require("[Content_Types].xml" in z.namelist() and "_rels/.rels" in z.namelist(), "DOCX package metadata missing")
                    xml = ET.fromstring(z.read("word/document.xml"))
                b = xml.find(ns+"body")
                lines = ["".join((e.text or "") if e.tag == ns+"t" else "\t" for e in para.iter() if e.tag in (ns+"t", ns+"tab")) for para in b]
                require(lines == text.split("\n"), "DOCX paragraphs/tabs mismatch")
        require(src.read_bytes() == before and not list(root.glob("*.partial")), "Source or output isolation failed")
        print(json.dumps({"status":"pass","bundleSha256":args.bundle_sha256,"exeSha256":args.exe_sha256,"actions":list(exts),"fixture":root.name},indent=2))
    finally:
        child.stdin.close()
        try:
            child.wait(5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
