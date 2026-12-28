"""Actual local stdio client and byte/authority regressions; synthetic files only."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools/testing/filetype-test-pack-mcp.py"
CLI = SCRIPT.with_name("filetype-test-pack.py")
spec = importlib.util.spec_from_file_location("fixture_adapter", SCRIPT)
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)
core = adapter.core
META = {adapter.PREFIX + "protocolVersion": adapter.MODERN,
        adapter.PREFIX + "clientCapabilities": {}}


class Client:
    def __init__(self, scratch, modern=False):
        self.proc = subprocess.Popen([sys.executable, "-I", "-B", str(SCRIPT), "--scratch-root", str(scratch)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.queue = queue.Queue()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()
        self.ident = 0
        self.modern = modern

    def read(self):
        while True:
            line = self.proc.stdout.readline(adapter.MAX_REPLY + 1)
            if not line:
                self.queue.put(None)
                break
            self.queue.put(line)

    def raw(self, data):
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def receive(self):
        line = self.queue.get(timeout=20)
        if not line or len(line) > adapter.MAX_REPLY:
            raise AssertionError("Missing or oversized MCP response")
        return json.loads(line)

    def rpc(self, method, params=None, *, add_meta=True):
        self.ident += 1
        body = dict(params or {})
        if self.modern and add_meta:
            body.setdefault("_meta", META)
        self.raw((json.dumps({"jsonrpc": "2.0", "id": self.ident,
                              "method": method, "params": body}) + "\n").encode())
        response = self.receive()
        if response["id"] != self.ident:
            raise AssertionError("Mismatched RPC ID")
        return response

    def notify(self, method, **params):
        self.raw((json.dumps({"jsonrpc": "2.0", "method": method, "params": params}) + "\n").encode())

    def legacy_init(self):
        response = self.rpc("initialize", {"protocolVersion": adapter.LEGACY, "capabilities": {},
                                          "clientInfo": {"name": "synthetic-test", "version": "1"}})
        assert response["result"]["protocolVersion"] == adapter.LEGACY
        self.notify("notifications/initialized")

    def call(self, tool_name, **args):
        response = self.rpc("tools/call", {"name": "filetype_" + tool_name, "arguments": args})
        if "result" in response:
            actual = response["result"]
            assert json.loads(actual["content"][0]["text"]) == actual["structuredContent"]
        return response

    def close(self):
        if not self.proc.stdin.closed:
            self.proc.stdin.close()
        try:
            code = self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
            raise
        self.reader.join(5)
        stderr = self.proc.stderr.read()
        self.proc.stdout.close()
        self.proc.stderr.close()
        return code, stderr


class Tests(unittest.TestCase):
    def setUp(self):
        parent = None
        for raw in [os.environ.get("FILETYPE_TEST_SCRATCH"), os.environ.get("RUNNER_TEMP"), tempfile.gettempdir()]:
            if raw:
                try:
                    parent = core.local_scratch(raw)
                    break
                except (OSError, core.Refused, core.ARCHIVE.InputError, core.ARCHIVE.Finding):
                    if os.environ.get("FILETYPE_TEST_SCRATCH") == raw:
                        raise
        self.assertIsNotNone(parent, "Set FILETYPE_TEST_SCRATCH to a dedicated local directory")
        self.temp = tempfile.TemporaryDirectory(prefix="ftt-mcp-test-", dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def client(self, modern=False, init=True):
        c = Client(self.root, modern)
        self.addCleanup(self.close, c)
        if init and not modern:
            c.legacy_init()
        return c

    def close(self, c):
        if not c.proc.stdout.closed:
            self.assertEqual(c.close(), (0, b""))

    def cli(self, *args):
        run = subprocess.run([sys.executable, "-I", "-B", str(CLI), *args],
                             capture_output=True, timeout=20)
        self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
        return json.loads(run.stdout)

    def data(self, response, error=False):
        self.assertEqual(response["result"]["isError"], error, response)
        return response["result"]["structuredContent"]

    def plan(self, c, name, **kwargs):
        return self.data(c.call("plan", name=name, **kwargs))

    def generate(self, c, name, **kwargs):
        planned = self.plan(c, name, **kwargs)
        return self.data(c.call("generate", name=name, approve_plan=planned["plan_sha256"], **kwargs))

    def test_legacy_actual_wire_and_cli_parity(self):
        c = self.client()
        rows = c.rpc("tools/list")["result"]["tools"]
        self.assertEqual([r["name"] for r in rows], [r["name"] for r in adapter.TOOLS])
        self.assertEqual(set(rows[0]["inputSchema"]["properties"]["profile"]["enum"]), set(adapter.PROFILES))
        self.assertEqual(self.data(c.call("list")), self.cli("list"))
        self.assertEqual(self.data(c.call("describe", id="png-red")), self.cli("describe", "png-red"))
        planned = self.plan(c, "first", profile="all")
        reference = self.cli("plan", "--scratch-root", str(self.root), "--name", "first", "--profile", "all")
        self.assertEqual({k:v for k,v in planned.items() if k!="name"}, reference)
        self.assertEqual(list(self.root.iterdir()), [])
        made = self.data(c.call("generate", name="first", profile="all", approve_plan=planned["plan_sha256"]))
        self.assertEqual(made["manifest_sha256"], reference["plan"]["manifest_sha256"])
        self.assertEqual(made["semantic_oracles"], "not-run")
        proof = self.data(c.call("verify", pack_id=made["pack_id"], manifest_sha256=made["manifest_sha256"]))
        self.assertEqual(proof, self.cli("verify", "--scratch-root", str(self.root), "--name", "first",
                                        "--manifest-sha256", made["manifest_sha256"]))
        plan2 = self.cli("plan", "--scratch-root", str(self.root), "--name", "second", "--profile", "all")
        self.cli("generate", "--scratch-root", str(self.root), "--name", "second", "--profile", "all",
                 "--approve-plan", plan2["plan_sha256"])
        self.assertEqual((self.root/"first"/"manifest.json").read_bytes(), (self.root/"second"/"manifest.json").read_bytes())
        self.assertEqual(plan2["plan"]["manifest_sha256"], made["manifest_sha256"])
        self.assertEqual(self.data(c.call("verify", pack_id="0"*32, manifest_sha256=made["manifest_sha256"]), True)["code"], "MCP_PACK_NOT_OWNED")

    def test_modern_discovery_and_per_request_metadata(self):
        c = self.client(modern=True)
        discover = c.rpc("server/discover", add_meta=False)["result"]
        self.assertEqual(discover["supportedVersions"], [adapter.MODERN, adapter.LEGACY])
        self.assertEqual(discover["resultType"], "complete")
        self.assertEqual(discover["cacheScope"], "private")
        self.assertEqual(discover["ttlMs"], 0)
        error = c.rpc("tools/list", {"_meta": {adapter.PREFIX+"protocolVersion": "1900-01-01",
                                               adapter.PREFIX+"clientCapabilities": {}}})["error"]
        self.assertEqual(error["code"], -32022)
        self.assertEqual(error["data"]["requested"], "1900-01-01")
        for invalid in (None, {}, "private-record"):
            self.assertEqual(c.rpc("tools/list", {"_meta": {adapter.PREFIX+"protocolVersion": invalid,
                                                                          adapter.PREFIX+"clientCapabilities": {}}})["error"]["code"], -32602)
        self.assertEqual(c.rpc("tools/list", add_meta=False)["error"]["code"], -32600)
        self.assertEqual(c.rpc("tools/list", {"_meta": {adapter.PREFIX+"protocolVersion": adapter.MODERN}})["error"]["code"], -32602)
        tools = c.rpc("tools/list")["result"]
        self.assertEqual(tools["resultType"], "complete")
        self.assertEqual(tools["ttlMs"], 0)
        self.assertEqual(tools["_meta"][adapter.PREFIX+"serverInfo"], adapter.SERVER)
        made = self.generate(c, "selected", profile="all", select=["png-red","text-ascii"])
        response = c.call("verify", pack_id=made["pack_id"], manifest_sha256=made["manifest_sha256"])
        self.assertEqual(response["result"]["resultType"], "complete")
        self.assertEqual(self.data(response)["fixtures"], 2)

    def test_denials_no_writes_and_plan_replay(self):
        c = self.client()
        for response in (c.call("list", profile="unknown"), c.call("describe", id="../private"),
                         c.call("plan", name="x", scratch_root="private"),
                         c.call("generate", name="x", approve_plan="0"*64, command="echo"),
                         c.call("verify", pack_id="0"*32, manifest_sha256="0"*64, oracle="independent"),
                         c.call("plan", name="x", profile="all", select=["png-red","png-red"]),
                         c.call("plan", name="x", profile="all", select=[]),
                         c.call("plan", name="x", select=["png-bad-crc"])):
            self.assertTrue("error" in response or response["result"]["isError"])
        self.assertEqual(self.data(c.call("plan", name="../escape"), True)["code"], "PACK_NAME")
        self.assertEqual(self.data(c.call("plan", name="CON"), True)["code"], "PACK_NAME")
        unissued = self.cli("plan", "--scratch-root", str(self.root), "--name", "unissued")
        self.assertEqual(self.data(c.call("generate", name="unissued", approve_plan=unissued["plan_sha256"]), True)["code"], "PLAN_HASH")
        planned = self.plan(c, "fresh")
        wrong = self.data(c.call("generate", name="fresh", approve_plan="0"*64), True)
        self.assertEqual(wrong["code"], "PLAN_HASH")
        self.assertEqual(list(self.root.iterdir()), [])
        (self.root/"fresh").write_bytes(b"synthetic collision")
        self.assertEqual(self.data(c.call("generate", name="fresh", approve_plan=planned["plan_sha256"]), True)["code"], "DESTINATION_EXISTS")
        self.assertEqual((self.root/"fresh").read_bytes(), b"synthetic collision")
        made = self.generate(c, "done")
        self.assertTrue(c.call("verify", pack_id=made["pack_id"], manifest_sha256="0"*64)["result"]["isError"])
        self.assertTrue(c.call("generate", name="done", approve_plan=planned["plan_sha256"])["result"]["isError"])
        c.notify("tools/call", name="filetype_generate", arguments={"name":"notification", "approve_plan":planned["plan_sha256"]})
        c.rpc("ping")
        self.assertFalse((self.root/"notification").exists())

    def test_replacement_between_core_generation_and_enrollment(self):
        original_make_pack = core.make_pack
        path = self.root / "newpack"
        held = self.root / "held-original"
        with core.hold_dirs(self.root):
            session = adapter.Session(self.root)
            planned = session.call({"name": "filetype_plan",
                                    "arguments": {"name": "newpack", "select": ["png-red"]}})
            digest = planned["structuredContent"]["plan_sha256"]
            def changed(*args, **kwargs):
                result = original_make_pack(*args, **kwargs)
                path.rename(held)
                shutil.copytree(held, path)
                return result
            with patch.object(core, "make_pack", side_effect=changed):
                response = session.call({"name": "filetype_generate", "arguments": {
                    "name":"newpack", "select":["png-red"], "approve_plan":digest}})
            self.assertTrue(response["isError"])
            self.assertEqual(response["structuredContent"]["code"], "DIRECTORY_CHANGED")
            self.assertFalse(session.packs)
            self.assertEqual((path/"manifest.json").read_bytes(),(held/"manifest.json").read_bytes())
            self.assertEqual((path/"core"/"png-red.png").read_bytes(),(held/"core"/"png-red.png").read_bytes())

    def test_tamper_replacement_and_restart_refusal(self):
        c = self.client()
        a = self.generate(c, "pack", select=["png-red"])
        filename = self.root/"pack"/"core"/"png-red.png"
        original = filename.read_bytes()
        filename.write_bytes(b"wrong")
        self.assertEqual(self.data(c.call("verify", pack_id=a["pack_id"], manifest_sha256=a["manifest_sha256"]), True)["status"], "mismatch")
        filename.write_bytes(original)
        # A byte-identical replacement directory is not the remembered owned pack.
        (self.root/"pack").rename(self.root/"held")
        shutil.copytree(self.root/"held", self.root/"pack")
        self.assertEqual(self.data(c.call("verify", pack_id=a["pack_id"], manifest_sha256=a["manifest_sha256"]), True)["code"], "DIRECTORY_CHANGED")
        self.assertEqual(filename.read_bytes(), original)
        self.close(c)
        d = self.client()
        self.assertEqual(self.data(d.call("verify", pack_id=a["pack_id"], manifest_sha256=a["manifest_sha256"]), True)["code"], "MCP_PACK_NOT_OWNED")

    @unittest.skipUnless(os.name=="nt","actual Windows hardlink admission")
    def test_owned_pack_hardlink_refusal(self):
        c = self.client()
        made = self.generate(c, "linked", select=["png-red"])
        original = self.root/"linked"/"core"/"png-red.png"
        marker = self.root/"same-source.png"
        data = original.read_bytes()
        os.link(original, marker)
        refusal = self.data(c.call("verify", pack_id=made["pack_id"], manifest_sha256=made["manifest_sha256"]), True)
        self.assertEqual(refusal["status"], "refused")
        self.assertEqual((original.read_bytes(),marker.read_bytes()),(data,data))

    @unittest.skipUnless("structured" in adapter.PROFILES, "structured profile not present in reviewed core")
    def test_structured_profile_when_available(self):
        c = self.client(modern=True)
        rows = self.data(c.call("list",profile="structured"))["fixtures"]
        self.assertEqual(rows,self.cli("list","--profile","structured")["fixtures"])
        negative = next(row["id"] for row in rows if row["validity"]=="intentional-invalid")
        planned = self.plan(c,"structured-negative",profile="structured",select=[negative])
        reference = self.cli("plan","--scratch-root",str(self.root),"--name","structured-negative",
                             "--profile","structured","--select",negative)
        self.assertEqual(planned["plan_sha256"],reference["plan_sha256"])
        made = self.data(c.call("generate",name="structured-negative",profile="structured",
                               select=[negative],approve_plan=planned["plan_sha256"]))
        proof = self.data(c.call("verify",pack_id=made["pack_id"],manifest_sha256=made["manifest_sha256"]))
        self.assertEqual((proof["fixtures"],proof["semantic_oracles"]),(1,"not-run"))

    def test_generation_cap(self):
        c = self.client()
        for i in range(adapter.MAX_GENERATIONS):
            self.generate(c, f"pack{i}", select=["text-empty"])
        planned = self.plan(c, "beyond", select=["text-empty"])
        outcome = self.data(c.call("generate", name="beyond", select=["text-empty"], approve_plan=planned["plan_sha256"]), True)
        self.assertEqual(outcome["code"], "MCP_GENERATION_LIMIT")
        self.assertFalse((self.root/"beyond").exists())
    def test_bounded_plans_frames_and_startup(self):
        c = self.client()
        for i in range(adapter.MAX_PLANS):
            self.plan(c, f"p{i}")
        self.assertEqual(self.data(c.call("plan", name="overflow"), True)["code"], "MCP_PLAN_LIMIT")
        self.assertEqual(list(self.root.iterdir()), [])
        c.raw(b'{"jsonrpc":"2.0","id":1,"id":2,"method":"ping"}\n')
        self.assertEqual(c.receive()["error"]["code"], -32700)
        c.raw(b'{"jsonrpc":"2.0","id":NaN,"method":"ping"}\n')
        self.assertEqual(c.receive()["error"]["code"], -32700)
        self.close(c)
        for data in (b"x"*(adapter.MAX_INPUT+1)+b"\n", b'{"jsonrpc":"2.0"'):
            run = subprocess.run([sys.executable,"-I","-B",str(SCRIPT),"--scratch-root",str(self.root)],
                                 input=data,capture_output=True,timeout=10)
            self.assertEqual((run.returncode,run.stdout), (2,b""))
        refused = subprocess.run([sys.executable,"-I","-B",str(SCRIPT),"--scratch-root","relative"],
                                 input=b"",capture_output=True,timeout=10)
        self.assertEqual((refused.returncode,refused.stdout), (2,b""))
        for flags in ([], ["-I"], ["-B"]):
            run = subprocess.run([sys.executable,*flags,str(SCRIPT),"--scratch-root",str(self.root)],
                                 input=b"",capture_output=True,timeout=10)
            self.assertEqual((run.returncode,run.stdout),(2,b""))
            self.assertIn(b"requires Python -I -B",run.stderr)

    @unittest.skipUnless(os.name=="nt","actual Windows lifetime directory hold")
    def test_windows_startup_root_held(self):
        c = self.client()
        planned = self.plan(c, "refused", select=["png-red"])
        moved = self.root.with_name(self.root.name+"-moved")
        # Windows sharing semantics vary with the actual filesystem/rename API.
        # If a held directory can nevertheless be moved, the identity guard
        # must refuse a replacement directory before any path-based operation.
        try:
            self.root.rename(moved)
        except OSError:
            self.assertTrue(self.root.is_dir())
            print("Native rename denied by held root", flush=True)
            self.data(c.call("list"))
        else:
            try:
                self.root.mkdir()
                self.assertEqual(self.data(c.call("generate", name="refused", select=["png-red"], approve_plan=planned["plan_sha256"]), True)["code"], "DIRECTORY_CHANGED")
                print("Native rename admitted by OS; replacement root refused before writes", flush=True)
                self.assertEqual(list(self.root.iterdir()), [])
            finally:
                self.root.rmdir()
                moved.rename(self.root)
            self.data(c.call("list"))


if __name__ == "__main__":
    unittest.main()
