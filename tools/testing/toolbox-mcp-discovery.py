"""Opt-in static MCP discovery over local standard input and output."""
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


def call(params):
    if set(params) - {"name", "arguments", "_meta"}:
        raise ValueError
    name = params.get("name")
    args = params.get("arguments", {})
    if type(args) is not dict:
        raise ValueError
    if name == "toolbox_list" and set(args) <= {"category"}:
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


def main():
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
                reply(ident, {"tools": TOOLS})
        elif method == "tools/call":
            try:
                reply(ident, call(params))
            except ValueError:
                fault(ident, -32602, "Unknown tool or invalid arguments")
        else:
            fault(ident, -32601, "Method not found")


if __name__ == "__main__":
    raise SystemExit(main())
