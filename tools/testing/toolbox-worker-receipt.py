"""Check trusted worker receipts without running work or changing files."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_JSON = 128 * 1024
MAX_ARTIFACT = 64 * 1024 * 1024
MAX_READ = 256 * 1024 * 1024
MAX_RECEIPTS = 128
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/@+-]{0,159}\Z")
FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,119}\Z")
DEVICES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)),
           *(f"LPT{i}" for i in range(10))}
SHARED = {"schema", "source", "tool", "inputs", "output", "effects"}
STATUSES = {"passed", "failed", "not_run"}
RECEIPT_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,110}\.json\Z")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def reparse(info):
    return bool(getattr(info, "st_file_attributes", 0)
                & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and not reparse(info), "invalid_file_type")
    return info


def directory(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and not reparse(info), "invalid_directory_type")
    return path.resolve(strict=True)


def duplicate_keys(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "duplicate_json_key")
        result[k] = v
    return result


def bad_constant(_):
    raise ValueError("invalid_json_constant")


def load_json(path):
    require(regular(path).st_size <= MAX_JSON, "json_limit")
    with path.open("rb") as handle:
        raw = handle.read(MAX_JSON + 1)
    require(len(raw) <= MAX_JSON, "json_limit")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=duplicate_keys,
                          parse_constant=bad_constant)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("invalid_json") from exc


def match(regex, value):
    return isinstance(value, str) and regex.fullmatch(value) is not None


def flat(name):
    return (match(FILE, name) and not name.endswith((".", " "))
            and name.split(".")[0].rstrip().upper() not in DEVICES)


def validate(doc, receipt):
    expected = SHARED | ({"status", "duration_ms"} if receipt else set())
    require(isinstance(doc, dict) and set(doc) == expected and type(doc["schema"]) is int
            and doc["schema"] == 1, "invalid_schema")
    require(match(LABEL, doc["source"]), "invalid_source")
    require(doc["effects"] == "read_only", "external_or_mutating_work")
    tool = doc["tool"]
    require(isinstance(tool, dict) and set(tool) == {"name", "version", "sha256"}
            and match(LABEL, tool["name"]) and match(LABEL, tool["version"])
            and match(DIGEST, tool["sha256"]), "invalid_tool_identity")
    inputs = doc["inputs"]
    require(isinstance(inputs, dict) and 1 <= len(inputs) <= 32
            and all(flat(k) and match(DIGEST, v) for k, v in inputs.items()),
            "invalid_input_identity")
    folded = {k.casefold() for k in inputs}
    require(len(folded) == len(inputs), "ambiguous_input_names")
    out = doc["output"]
    if receipt:
        require(isinstance(out, dict) and set(out) == {"name", "sha256"}
                and match(DIGEST, out["sha256"]), "invalid_output_identity")
        name = out["name"]
        require(isinstance(doc["status"], str) and doc["status"] in STATUSES,
                "invalid_status")
        ms = doc["duration_ms"]
        require(type(ms) is int and 0 <= ms <= 604800000, "invalid_duration")
    else:
        name = out
    require(flat(name) and name.casefold() not in folded, "invalid_output_name")
    return doc


class Hashes:
    def __init__(self, root):
        self.root = root
        self.memo = {}
        self.bytes = 0

    def hash(self, name):
        if name in self.memo:
            return self.memo[name]
        result = None
        try:
            path = self.root / name
            before = regular(path)
            require(path.resolve(strict=True).parent == self.root, "artifact_leaves_root")
            require(before.st_size <= MAX_ARTIFACT and self.bytes + before.st_size <= MAX_READ,
                    "artifact_read_limit")
            with path.open("rb") as handle:
                first = os_identity(os.fstat(handle.fileno()))
                require(first == os_identity(before), "artifact_changed")
                remaining = before.st_size
                h = hashlib.sha256()
                while remaining:
                    chunk = handle.read(min(1024 * 1024, remaining))
                    require(bool(chunk), "artifact_changed")
                    self.bytes += len(chunk)
                    remaining -= len(chunk)
                    h.update(chunk)
                require(not handle.read(1) and os_identity(os.fstat(handle.fileno())) == first
                        and os_identity(regular(path)) == first, "artifact_changed")
            result = h.hexdigest()
        except (ValueError, OSError):
            pass
        self.memo[name] = result
        return result


def os_identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def reason(doc, request, hashes, outputs):
    if doc["status"] != "passed":
        return "receipt_not_passed"
    if request is not None:
        for key in ("source", "tool", "inputs"):
            if request[key] != doc[key]:
                return f"{key}_mismatch"
        if request["output"] != doc["output"]["name"]:
            return "output_identity_mismatch"
    if any(hashes.hash(k) != v for k, v in sorted(doc["inputs"].items())):
        return "input_evidence_mismatch"
    if outputs.hash(doc["output"]["name"]) != doc["output"]["sha256"]:
        return "output_evidence_mismatch"
    return "exact_read_only_receipt_match"


def check(args):
    note = validate(load_json(args.receipt), True)
    request = validate(load_json(args.request), False)
    hashes = Hashes(directory(args.root))
    outputs = Hashes(directory(args.output_root)) if args.output_root else hashes
    rule = reason(note, request, hashes, outputs)
    hit = rule == "exact_read_only_receipt_match"
    return {"schema": 1, "status": "hit" if hit else "miss", "reason": rule,
            "executed": False, "writes": False}, 0 if hit else 1


def stats(args):
    where = directory(args.directory)
    hashes = Hashes(directory(args.root))
    outputs = Hashes(directory(args.output_root)) if args.output_root else hashes
    candidates = []
    for index, item in enumerate(where.iterdir()):
        require(index < MAX_RECEIPTS, "receipt_directory_limit")
        if match(RECEIPT_NAME, item.name) and flat(item.name):
            candidates.append(item)
    states = dict.fromkeys(("passed", "failed", "not_run", "stale", "invalid"), 0)
    seconds = dict.fromkeys(states, 0)
    for item in sorted(candidates):
        try:
            doc = validate(load_json(item), True)
        except (OSError, ValueError):
            states["invalid"] += 1
            continue
        status = doc["status"]
        if status == "passed" and reason(doc, None, hashes, outputs) != "exact_read_only_receipt_match":
            status = "stale"
        states[status] += 1
        seconds[status] += doc["duration_ms"]
    return {"schema": 1, "mode": "stats", "counts": states, "duration_ms": seconds,
            "observed_duration_ms": sum(seconds.values()), "executed": False, "writes": False}, 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    check_cmd = sub.add_parser("check")
    check_cmd.add_argument("receipt", type=Path)
    check_cmd.add_argument("request", type=Path)
    check_cmd.add_argument("--root", required=True, type=Path)
    stats_cmd = sub.add_parser("stats")
    stats_cmd.add_argument("directory", type=Path)
    stats_cmd.add_argument("--root", required=True, type=Path)
    for command in (check_cmd, stats_cmd):
        command.add_argument("--output-root", type=Path)
    args = parser.parse_args(argv)
    try:
        output, code = check(args) if args.action == "check" else stats(args)
    except (OSError, ValueError) as exc:
        output = {"schema": 1, "status": "invalid", "reason": str(exc) if type(exc) is ValueError
                  else "input_not_readable", "executed": False, "writes": False}
        code = 2
    print(json.dumps(output, separators=(",", ":")))
    return code


if __name__ == "__main__":
    sys.exit(main())
