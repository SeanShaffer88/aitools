"""Offline reduction of previously collected, pinned UIA observations.
Never invokes a provider, application, network or input action. Not native QA.
"""
import argparse
import ctypes
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat

LIMIT = 4 * 1024 * 1024
MAX_NODES = 2000
MAX_DEPTH = 32
SHA = re.compile(r"[0-9a-f]{64}")
ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,7})?(?:Z|\+00:00)")
DEVICE = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$|CLOCK\$)", re.I)
MANUAL = {"keyboard", "focus-order", "navigation", "visual", "accessibility", "behavior"}


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def utc_start(value):
    need(isinstance(value, str) and UTC.fullmatch(value) is not None, "UTC start required")
    # Calendar validity; do not truncate/normalize exact fractional text.
    datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S")
    return value


def validate_windows_path(raw):
    """Lexical validation only. Native fixed-drive gate follows separately."""
    need(isinstance(raw, str) and 3 < len(raw) <= 1024 and re.match(r"^[A-Za-z]:\\", raw), "absolute drive path required")
    need("/" not in raw and ":" not in raw[2:] and not any(ord(c) < 32 for c in raw), "device, stream or noncanonical path")
    parts = raw[3:].split("\\")
    for part in parts:
        need(part and part not in (".", "..") and not part.endswith((".", " ")) and not any(c in '<>"|?*' for c in part), "unsafe path component")
        need(not DEVICE.fullmatch(part.split(".", 1)[0].rstrip(" ")), "DOS device component")
        need(not re.search(r"~[0-9]+(?:\.|$)", part, re.I), "short-name alias")
    p = PureWindowsPath(raw)
    need(str(p) == raw and p.drive and p.root == "\\", "noncanonical absolute path")
    return p


def local_drive_mapping(path):
    """Root-only admission; never pass the full evidence path to an OS query."""
    need(os.name == "nt", "Windows fixed-drive evidence required")
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    root = path.anchor
    drive_type = k.GetDriveTypeW
    drive_type.argtypes = [w.LPCWSTR]; drive_type.restype = w.UINT
    need(drive_type(root) == 3, "not fixed local drive")
    query = k.QueryDosDeviceW
    query.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD]; query.restype = w.DWORD
    buf = ctypes.create_unicode_buffer(4096)
    n = query(path.drive, buf, len(buf))
    need(0 < n < len(buf), "drive mapping unavailable")
    names = [x for x in buf[:n].split("\0") if x]
    need(len(names) == 1 and re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", names[0], re.I), "ambiguous, mapped or substituted drive")
    return names[0]


def volume_root_check(path):
    """Full-path volume query only AFTER explicit ordinary ancestor/leaf checks."""
    need(os.name == "nt", "Windows fixed-drive evidence required")
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    volume_path = k.GetVolumePathNameW
    volume_path.argtypes = [w.LPCWSTR, w.LPWSTR, w.DWORD]; volume_path.restype = w.BOOL
    vb = ctypes.create_unicode_buffer(1024)
    need(volume_path(str(path), vb, len(vb)) and vb.value.casefold() == path.anchor.casefold(), "mounted/other volume root")
    return vb.value.casefold()


def ordinary(s):
    return not stat.S_ISLNK(s.st_mode) and not getattr(s, "st_file_attributes", 0) & 0x400


def cross_identity(s):
    # Windows path and open-handle st_ctime_ns are NOT assumed identical.
    return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_nlink)


def same_api_identity(s):
    return (*cross_identity(s), s.st_ctime_ns)


def ancestor_state(path):
    result = []
    for parent in reversed(path.parents):
        s = parent.lstat()
        need(ordinary(s) and stat.S_ISDIR(s.st_mode) and s.st_ino != 0, "unsafe evidence ancestor")
        result.append((str(parent), s.st_dev, s.st_ino, getattr(s, "st_file_attributes", 0)))
    return tuple(result)


def evidence_path_state(path):
    """Root-only mapping, ordinary ancestors top-down, ordinary leaf, then volume.

    No full-path query is requested for a detected reparse ancestor/leaf. This
    ordering cannot make pathname checks atomic against a hostile concurrent
    replacement; it is not network isolation and does not prove zero OS probes.
    """
    mapping = local_drive_mapping(path)
    ancestors = ancestor_state(path)
    leaf = path.lstat()
    need(ordinary(leaf) and stat.S_ISREG(leaf.st_mode) and leaf.st_nlink == 1
         and leaf.st_ino != 0 and 0 < leaf.st_size <= LIMIT, "unsafe evidence file")
    volume = volume_root_check(path)
    # The full-path query is complete, but a path could have changed during it.
    # Recheck root-only mapping/ordinary ancestors/leaf before proceeding.
    need(local_drive_mapping(path) == mapping and ancestor_state(path) == ancestors,
         "path changed during volume query")
    final = path.lstat()
    need(ordinary(final) and stat.S_ISREG(final.st_mode) and same_api_identity(final) == same_api_identity(leaf),
         "leaf changed during volume query")
    return mapping, ancestors, volume, final


def safe_json(data):
    """Bound depth before parsing, reject duplicates/nonstandard constants."""
    need(isinstance(data, bytes) and 0 < len(data) <= LIMIT, "JSON byte bound")
    text = data.decode("utf-8-sig", "strict")
    stack, in_string, escaped = [], False, False
    for c in text:
        if in_string:
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                in_string = False
        elif c == '"':
            in_string = True
        elif c in "[{":
            stack.append(c)
            need(len(stack) <= MAX_DEPTH, "JSON depth bound")
        elif c in "]}":
            need(stack and stack.pop() == ("]}".index(c) == 0 and "[" or "{"), "unbalanced JSON")
    need(not stack and not in_string, "incomplete JSON")
    def unique(pairs):
        out = {}
        for k, v in pairs:
            need(k not in out, "duplicate JSON key")
            out[k] = v
        return out
    def bad_constant(_):
        raise ValueError("nonstandard JSON constant")
    return json.loads(text, object_pairs_hook=unique, parse_constant=bad_constant)


def read_pinned_json(raw, digest):
    need(isinstance(digest, str) and SHA.fullmatch(digest), "exact lowercase SHA required")
    validate_windows_path(raw)
    path = Path(raw)
    mapping, ancestors, volume, before = evidence_path_state(path)
    with path.open("rb") as f:
        opened = os.fstat(f.fileno())
        need(ordinary(opened) and stat.S_ISREG(opened.st_mode) and cross_identity(opened) == cross_identity(before), "opened identity differs")
        # Recheck pathname/ancestors before reading any bytes; then hold file
        # while checking. This is bounded observation, not atomic hostile-tree proof.
        opened_mapping, opened_ancestors, opened_volume, now = evidence_path_state(path)
        need(same_api_identity(now) == same_api_identity(before)
             and (opened_mapping, opened_ancestors, opened_volume) == (mapping, ancestors, volume), "path changed before read")
        data = f.read(LIMIT + 1)
        after = os.fstat(f.fileno())
        final_mapping, final_ancestors, final_volume, final = evidence_path_state(path)
        need(ordinary(after) and ordinary(final) and stat.S_ISREG(after.st_mode) and stat.S_ISREG(final.st_mode)
             and same_api_identity(opened) == same_api_identity(after)
             and same_api_identity(before) == same_api_identity(final)
             and cross_identity(after) == cross_identity(final)
             and len(data) == before.st_size
             and (final_mapping, final_ancestors, final_volume) == (mapping, ancestors, volume), "evidence changed during read")
    need(hashlib.sha256(data).hexdigest() == digest, "evidence hash mismatch")
    return safe_json(data)


def bounded_text(value, length):
    return isinstance(value, str) and len(value) <= length and not any(ord(c) < 32 for c in value)


def validate_plan(plan, case):
    need(isinstance(case, str) and ID.fullmatch(case), "invalid case identifier")
    need(isinstance(plan, dict) and set(plan) == {"schemaVersion", "locale", "cases"}
         and type(plan["schemaVersion"]) is int and plan["schemaVersion"] == 1 and plan["locale"] == "en-US", "plan shape")
    cases = plan["cases"]
    need(isinstance(cases, dict) and 1 <= len(cases) <= 64 and case in cases, "case roster")
    for key, spec in cases.items():
        need(ID.fullmatch(key) is not None and isinstance(spec, dict) and set(spec) == {"manual", "required"}, "case shape")
        manual, rules = spec["manual"], spec["required"]
        need(isinstance(manual, list) and 0 < len(manual) <= len(MANUAL)
             and all(isinstance(x, str) and x in MANUAL for x in manual) and len(set(manual)) == len(manual), "manual review codes")
        need(isinstance(rules, list) and len(rules) <= 64, "rule count")
        seen = set()
        for r in rules:
            need(isinstance(r, dict) and {"id", "name"} <= set(r) <= {"id", "name", "role", "enabled", "keyboardFocusable"}, "rule shape")
            need(isinstance(r["id"], str) and ID.fullmatch(r["id"]) and r["id"] not in seen and bounded_text(r["name"], 1024) and bool(r["name"]), "rule identifier/name")
            seen.add(r["id"])
            need("role" not in r or (bounded_text(r["role"], 128) and bool(r["role"])), "rule role")
            need(all(type(r[x]) is bool for x in ("enabled", "keyboardFocusable") if x in r), "rule flags")
    return cases[case]


def reduce_snapshot(plan, case, snapshot, pid, start):
    need(type(pid) is int and 1 <= pid <= 2147483647, "process identifier")
    utc_start(start)
    spec = validate_plan(plan, case)
    out = {"schemaVersion": 1, "case": case, "nativeQualification": "not-established",
           "uiObservation": "held", "findings": [], "manualReviewRequired": spec["manual"],
           "limits": ["Names and roles are provider observations only.",
                      "A matched rule is not a native test result.",
                      "No focus order, input, route, screenshots, application identity or behavior inferred."]}
    def hold(reason):
        out["findings"].append({"id": "provider-admission", "status": "held", "reason": reason})
        return out
    if (not isinstance(snapshot, dict) or type(snapshot.get("schemaVersion")) is not int
        or snapshot.get("schemaVersion") != 1 or snapshot.get("scope") != "LiveOwnedUiAutomation"
        or snapshot.get("valid") is not True or snapshot.get("status") != "Pass"
        or snapshot.get("truncated") is not False or snapshot.get("error") is not None
        or snapshot.get("workflow") != [] or type(snapshot.get("processId")) is not int
        or snapshot.get("processId") != pid or snapshot.get("startUtc") != start):
        return hold("invalid, partial, action-bearing or wrong-process snapshot")
    utc_start(snapshot["startUtc"])
    nodes = snapshot.get("nodes")
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= MAX_NODES:
        return hold("missing or out-of-bound node roster")
    fields = ("enabled", "keyboardFocusable", "password", "offscreen", "hasKeyboardFocus")
    for node in nodes:
        if (not isinstance(node, dict) or not bounded_text(node.get("name"), 1024)
            or not bounded_text(node.get("automationId"), 512) or not bounded_text(node.get("controlType"), 128)
            or any(type(node.get(k)) is not bool for k in fields)
            or not isinstance(node.get("patterns"), list) or len(node["patterns"]) > 32
            or any(not bounded_text(v, 128) for v in node["patterns"])):
            return hold("malformed provider node")
    if not spec["required"]:
        out["findings"].append({"id": "manual-only", "status": "held", "reason": "actual manual evidence required"})
        return out
    all_match = True
    for rule in spec["required"]:
        candidates = [n for n in nodes if n["name"] == rule["name"] and ("role" not in rule or n["controlType"] == rule["role"])]
        observed = [n for n in candidates if not n["offscreen"] and not n["password"]]
        match = len(candidates) == len(observed) == 1 and all(observed[0][k] == rule[k] for k in ("enabled", "keyboardFocusable") if k in rule)
        out["findings"].append({"id": rule["id"], "status": "observed" if match else "held",
            "candidateCount": len(candidates), "visibleNonPasswordCount": len(observed),
            "keyboardFocusObserved": observed[0]["hasKeyboardFocus"] if match else None,
            "reason": "exact visible provider node" if match else "missing, ambiguous, offscreen or unexpected state"})
        all_match &= match
    if all_match:
        out["uiObservation"] = "matched"
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--plan", required=True); p.add_argument("--plan-sha256", required=True)
    p.add_argument("--case", required=True); p.add_argument("--snapshot", required=True)
    p.add_argument("--snapshot-sha256", required=True); p.add_argument("--expected-pid", required=True, type=int)
    p.add_argument("--expected-start-utc", required=True)
    a = p.parse_args()
    try:
        utc_start(a.expected_start_utc)
        plan = read_pinned_json(a.plan, a.plan_sha256); snap = read_pinned_json(a.snapshot, a.snapshot_sha256)
        result = reduce_snapshot(plan, a.case, snap, a.expected_pid, a.expected_start_utc)
        result["planSHA256"] = a.plan_sha256; result["snapshotSHA256"] = a.snapshot_sha256
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0 if result["uiObservation"] == "matched" else 3
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        # Do not print raw paths, UI strings, process IDs, timestamps or exceptions.
        print(json.dumps({"schemaVersion": 1, "nativeQualification": "not-established", "uiObservation": "held",
            "findings": [{"id": "evidence-admission", "status": "held", "reason": "invalid, mismatched or unreadable evidence"}]}, sort_keys=True))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
