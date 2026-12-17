"""Plan a route for a ctxslice packet without running or transferring anything."""
import argparse
import json
import stat
from pathlib import Path

MAX_PACKET = 48000
MODES = ("diff", "symbol", "errors", "packet")
LIGHT = ("summarize", "docstring", "classify_log")
CODING = ("test", "fix", "refactor")


def reject_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def reject_constant(_value):
    raise ValueError("unsupported JSON constant")


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def string(value, max_len=MAX_PACKET):
    return isinstance(value, str) and len(value) <= max_len


def visible_path(value):
    return (string(value, 1024) and bool(value) and "\\" not in value
            and ":" not in value and not any(ord(c) < 32 or ord(c) == 127 for c in value)
            and all(seg and seg not in {".", ".."} and not seg.endswith((" ", "."))
                    for seg in value.split("/")))


def read_packet(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_size > MAX_PACKET
            or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
        raise ValueError("packet must be a small regular file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_PACKET + 1)
    if len(raw) > MAX_PACKET:
        raise ValueError("packet byte limit exceeded")
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=reject_duplicates,
                     parse_constant=reject_constant)
    if (not isinstance(doc, dict) or not integer(doc.get("schema"), 1, 1)
            or doc.get("mode") not in MODES or type(doc.get("truncated")) is not bool
            or not integer(doc.get("budget_tokens"), 128, 12000)
            or not integer(doc.get("estimated_tokens"), 1, doc["budget_tokens"])):
        raise ValueError("invalid ctxslice packet envelope")
    measured = (len(raw) + 3) // 4
    if measured != doc["estimated_tokens"]:
        raise ValueError("packet bytes do not match the ctxslice estimate")
    fields = {"schema", "mode", "budget_tokens", "estimated_tokens", "truncated",
              "diagnostics", "slices", "symbols", "notes", "omitted", "goal", "revision",
              "snapshot"}
    if set(doc) - fields:
        raise ValueError("unknown packet field")
    for key in ("notes",):
        if key in doc and (not isinstance(doc[key], list) or not all(string(x) for x in doc[key])):
            raise ValueError("invalid packet notes")
    omitted = doc.get("omitted", {})
    if not isinstance(omitted, dict) or any(not integer(x, 0, 2**31 - 1) for x in omitted.values()):
        raise ValueError("invalid omissions")
    files = set()
    for key, maximum in (("diagnostics", 32), ("slices", 256), ("symbols", 64)):
        rows = doc.get(key)
        if not isinstance(rows, list) or len(rows) > maximum:
            raise ValueError("invalid packet rows")
        for row in rows:
            if not isinstance(row, dict) or "file" not in row:
                raise ValueError("invalid packet row")
            name = row["file"]
            if name is not None or key != "diagnostics":
                if not visible_path(name):
                    raise ValueError("invalid workspace-relative packet file")
                files.add(name)
            if key == "slices":
                if (not integer(row.get("start_line"), 1, 2**31 - 1)
                        or not integer(row.get("end_line"), row["start_line"], 2**31 - 1)
                        or not string(row.get("reason"))
                        or (("code" in row) == ("diff" in row))
                        or not string(row.get("code", row.get("diff")))):
                    raise ValueError("invalid source slice")
            elif key == "symbols":
                if (not all(string(row.get(k)) for k in ("name", "kind", "signature", "reason"))
                        or not integer(row.get("line"), 1, 2**31 - 1)):
                    raise ValueError("invalid symbol row")
            elif (not string(row.get("message"))
                  or not integer(row.get("count"), 1, 2**31 - 1)
                  or any(row.get(x) is not None and not integer(row[x], 1, 2**31 - 1)
                         for x in ("line", "column"))
                  or (row.get("code") is not None and not string(row["code"]))):
                raise ValueError("invalid diagnostic row")
    return doc, files, len(raw)


def plan(doc, files, size, intent, hops):
    tokens = doc["estimated_tokens"]
    if intent == "architect":
        tier, reason = 3, "architecture_requires_judgment"
    elif doc["truncated"] or any(doc.get("omitted", {}).values()):
        tier, reason = 3, "packet_incomplete"
    elif intent == "deterministic":
        tier, reason = 0, "script_only_requested"
    elif intent in LIGHT and tokens <= 1500 and len(files) <= 1:
        tier, reason = 1, "small_local_summary"
    elif intent in CODING and 0 < len(files) <= 1 and hops <= 1 and tokens <= 3200:
        tier, reason = 2, "bounded_local_draft"
    else:
        tier, reason = 3, "local_scope_or_budget_exceeded"
    result = {"schema": 1, "tier": tier, "reason": reason, "intent": intent,
              "projected_input_tokens": tokens, "packet_bytes": size,
              "visible_files": len(files), "hops": hops, "action": "none",
              "sent": False, "writes": False}
    return result, 10 if tier == 3 else 0


def route_preview(doc, result, ollama_available, cloud_reviewed):
    """Explain a recommendation; flags are declarations, not permissions."""
    tier, reason = result["tier"], result["reason"]
    if tier == 0:
        route = "script"
    elif tier in (1, 2):
        route = "ollama" if ollama_available else "none"
        if route == "none":
            reason = "ollama_not_available_no_cloud_fallback"
    elif doc["truncated"] or any(doc.get("omitted", {}).values()):
        route, reason = "none", "rebuild_incomplete_packet"
    elif cloud_reviewed:
        route = "approved_cloud"
    else:
        route, reason = "none", "cloud_not_reviewed"
    return {"route": route, "reason": reason, "execution_allowed": False}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("invalid arguments")


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--intent", required=True, choices=(*LIGHT, *CODING, "architect", "deterministic"))
    parser.add_argument("--hops", choices=range(3), type=int, default=1)
    parser.add_argument("--preview-route", action="store_true",
                        help="include a route recommendation without running anything")
    parser.add_argument("--ollama-available", action="store_true",
                        help="declare that Ollama is available for this preview")
    parser.add_argument("--cloud-reviewed", action="store_true",
                        help="declare that a cloud provider and data policy were reviewed")
    parser.add_argument("--format", choices=("json",), default="json")
    try:
        args = parser.parse_args(argv)
        doc, files, size = read_packet(args.packet)
        result, code = plan(doc, files, size, args.intent, args.hops)
        if args.preview_route:
            result["route_preview"] = route_preview(
                doc, result, args.ollama_available, args.cloud_reviewed)
        elif args.ollama_available or args.cloud_reviewed:
            raise ValueError("route availability requires --preview-route")
    except (OSError, ValueError, RecursionError) as exc:
        message = "could not read packet" if isinstance(exc, OSError) else "invalid packet or arguments"
        result, code = {"schema": 1, "error": message, "action": "none", "sent": False}, 2
    print(json.dumps(result, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
