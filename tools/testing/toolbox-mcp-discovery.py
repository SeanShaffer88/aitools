"""Local MCP discovery with an optional pinned Windows Quick check."""
import argparse
import hashlib
import hmac
import os
from pathlib import Path
import re
import stat
import subprocess
import json
import sys

VERSION = "2025-11-25"
LIMIT = 4096
ROWS = {
    "ready": ("setup", "Check configured Toolbox files and free space.", "Windows launcher", "docs/TOOLBOX-DAILY.md"),
    "check-plan": ("testing", "Select tests for saved Git changes.", "Python 3.11+, Git", "docs/TOOLBOX-CHECK-PLAN.md"),
    "ctxslice": ("context", "Extract a small packet from selected code or saved errors.", "Python 3.11+; Git for diff mode", "docs/CTXSLICE.md"),
    "release-plan": ("release", "List planned release steps without starting them.", "Python 3.11+, reviewed recipe", "docs/TOOLBOX-RUN-CONTROLS.md"),
}
CAT = ["setup", "testing", "context", "release"]
TOOLS = [
    {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": properties, "required": required, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}}
    for name, description, properties, required in [
        ("toolbox_list", "List reviewed discovery entries.", {"category": {"type": "string", "enum": CAT}}, []),
        ("toolbox_describe", "Describe one exact tool ID.", {"id": {"type": "string", "enum": list(ROWS)}}, ["id"]),
    ]
]


QUICK_CHECK = {
    "name": "toolbox_quick_check",
    "description": "Run the installed Windows Toolbox Quick check. Returns only ready, not-ready, or unavailable.",
    "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
}


def matches_pin(path, expected):
    if not path.is_absolute() or not re.fullmatch(r"[0-9a-f]{64}", expected):
        return False
    for parent in reversed((path, *path.parents)):
        info = parent.lstat()
        test = stat.S_ISREG if parent == path else stat.S_ISDIR
        if not test(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return False
    with path.open("rb") as stream:
        data = stream.read(16 * 1024 * 1024 + 1)
    return len(data) <= 16 * 1024 * 1024 and hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected)


def quick_check(engine, engine_hash, launcher, launcher_hash):
    """Use owner-pinned launch settings. Return no paths, raw logs or error output."""
    try:
        if (os.name != "nt" or engine.name.lower() != "pwsh.exe"
                or launcher.name.lower() != "toolbox.ps1"
                or not matches_pin(engine, engine_hash)
                or not matches_pin(launcher, launcher_hash)):
            return "unavailable"
        # Keep standard Windows location variables. Do not inherit tokens or model settings.
        names = ("SystemRoot", "SystemDrive", "WINDIR", "ProgramFiles", "ProgramFiles(x86)",
                 "ProgramW6432", "ProgramData", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                 "USERNAME", "USERDOMAIN", "HOMEDRIVE", "HOMEPATH", "TEMP", "TMP")
        env = {name: os.environ[name] for name in names if name in os.environ}
        system = Path(env["SystemRoot"])
        env["PATH"] = str(system / "System32") + os.pathsep + str(system)
        env["PATHEXT"] = ".COM;.EXE;.BAT;.CMD"
        env["COMSPEC"] = str(system / "System32" / "cmd.exe")
        proc = subprocess.run(
            [str(engine), "-NoProfile", "-NonInteractive", "-File", str(launcher), "ready", "--text"],
            cwd=launcher.parent, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        first, _, _ = proc.stdout.partition(b"\n")
        if proc.returncode == 0 and re.fullmatch(rb"Toolbox [0-9.]+: ready\r?", first):
            return "ready"
        if proc.returncode == 1 and re.fullmatch(rb"Toolbox [0-9.]+: needs attention\r?", first):
            return "not-ready"
    except (OSError, KeyError, subprocess.TimeoutExpired):
        pass
    return "unavailable"


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def reply(ident, body, *, error=False):
    response = {"jsonrpc": "2.0", "id": ident, "error" if error else "result": body}
    raw = json.dumps(response, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    if len(raw) >= 8192:
        raise ValueError("response limit")
    sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


def fault(ident, code, message):
    reply(ident, {"code": code, "message": message}, error=True)


def call(params, check=None):
    if set(params) - {"name", "arguments", "_meta"}:
        raise ValueError
    name = params.get("name")
    args = params.get("arguments", {})
    if type(args) is not dict:
        raise ValueError
    if name == "toolbox_quick_check" and check is not None and not args:
        data = {"check": "toolbox_quick_check", "status": check(),
                "limit": "Does not run project tests or start the sandbox."}
    elif name == "toolbox_list" and set(args) <= {"category"}:
        category = args.get("category")
        if "category" in args and category not in CAT:
            raise ValueError
        data = {"tools": [{"id": key, "purpose": row[1]}
                          for key, row in ROWS.items() if category in (None, row[0])]}
    elif name == "toolbox_describe" and set(args) == {"id"}:
        ident = args["id"]
        if type(ident) is not str or ident not in ROWS:
            raise ValueError
        category, purpose, needs, guide = ROWS[ident]
        data = {"id": ident, "category": category, "purpose": purpose, "requirements": needs,
                "platforms": ["windows"] if ident == "ready" else ["windows", "linux"],
                "guide": guide, "limit": "Static description only. No test or readiness result."}
    else:
        raise ValueError
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=True)}]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--enable-windows-quick-check", nargs=4,
                        metavar=("PWSH", "PWSH_SHA256", "TOOLBOX", "TOOLBOX_SHA256"))
    opts = parser.parse_args(argv)
    check = None
    if opts.enable_windows_quick_check:
        if os.name != "nt":
            parser.error("Quick check needs Windows.")
        engine, engine_hash, launcher, launcher_hash = opts.enable_windows_quick_check
        check = lambda: quick_check(Path(engine), engine_hash, Path(launcher), launcher_hash)
    negotiated = ready = False
    while True:
        line = sys.stdin.buffer.readline(LIMIT + 1)
        if not line:
            return 0
        if len(line) > LIMIT or not line.endswith(b"\n"):
            return 2  # Close rather than interpret a fragmented frame.
        try:
            msg = json.loads(line.decode("utf-8"), object_pairs_hook=unique,
                             parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        except (ValueError, RecursionError):
            fault(None, -32700, "Invalid JSON")
            continue
        if (type(msg) is not dict or msg.get("jsonrpc") != "2.0"
                or type(msg.get("method")) is not str or set(msg) - {"jsonrpc", "id", "method", "params"}):
            fault(None, -32600, "Invalid request")
            continue
        method = msg["method"]
        params = msg.get("params", {})
        if "id" not in msg:
            if negotiated and method == "notifications/initialized" and type(params) is dict:
                ready = True
            continue
        ident = msg["id"]
        if type(ident) not in (int, str) or (type(ident) is str and len(ident) > 128):
            fault(None, -32600, "Invalid request ID")
        elif type(params) is not dict:
            fault(ident, -32602, "Invalid parameters")
        elif method == "ping":
            reply(ident, {})
        elif method == "initialize" and not negotiated:
            if (type(params.get("protocolVersion")) is not str or type(params.get("capabilities")) is not dict
                    or type(params.get("clientInfo")) is not dict):
                fault(ident, -32602, "Invalid initialization")
                continue
            reply(ident, {"protocolVersion": VERSION, "capabilities": {"tools": {}},
                          "serverInfo": {"name": "toolbox-discovery", "version": "0.1.0"}})
            negotiated = True
        elif not ready:
            fault(ident, -32600, "Initialization required")
        elif method == "tools/list":
            if set(params) - {"_meta"}:
                fault(ident, -32602, "Invalid list parameters")
            else:
                reply(ident, {"tools": TOOLS + ([QUICK_CHECK] if check else [])})
        elif method == "tools/call":
            try:
                reply(ident, call(params, check))
            except ValueError:
                fault(ident, -32602, "Unknown tool or invalid arguments")
        else:
            fault(ident, -32601, "Method not found")


if __name__ == "__main__":
    raise SystemExit(main())
