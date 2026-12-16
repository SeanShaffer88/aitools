"""Summarize local Toolbox run and reviewed fix evidence without printing raw records."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat

HEX = re.compile(r"[0-9a-f]{64}\Z")
RUN = re.compile(r"run-[0-9a-f]{32}\Z")
FILE = re.compile(r"receipt-[0-9a-f]{32}\.json\Z")
LIMIT = 1 << 20
MAX_RUNS = 4096
MAX_RECEIPTS = 128


def require(condition):
    if not condition:
        raise ValueError("invalid or unsupported input")


def safe(path, kind):
    for part in reversed([path, *path.parents]):
        info = part.lstat()
        mode = kind if part == path else stat.S_ISDIR
        require(mode(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 1024)
    return path


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def read(path, limit=LIMIT):
    safe(path, stat.S_ISREG)
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(len(raw) <= limit)
    return json.loads(raw, object_pairs_hook=unique), hashlib.sha256(raw).hexdigest()


def hex_digest(value):
    return type(value) is str and HEX.fullmatch(value)


def audit(root):
    result = dict(started=0, finished=0, zero_exit=0, nonzero_exit=0,
                  refused=0, timed_out=0, incomplete=0, invalid=0, elapsed_ms=0)
    safe(root, stat.S_ISDIR)
    with os.scandir(root) as entries:
        for i, entry in enumerate(entries):
            require(i < MAX_RUNS)
            if not RUN.fullmatch(entry.name):
                continue
            try:
                path = Path(entry.path)
                start, _ = read(path / "start.json", 8192)
                require(type(start) is dict and start.get("kind") == "tool-start")
            except (OSError, ValueError, RecursionError):
                result["invalid"] += 1
                continue
            result["started"] += 1
            try:
                end, _ = read(path / "finish.json", 8192)
                require(type(end) is dict and end.get("kind") == "tool-finish")
                status, code, elapsed = (end.get(k) for k in ("status", "exit_code", "elapsed_ms"))
                require(status in ("finished", "refused", "timed_out")
                        and type(code) is int and type(elapsed) is int and elapsed >= 0)
            except FileNotFoundError:
                result["incomplete"] += 1
                continue
            except (OSError, ValueError, RecursionError):
                result["invalid"] += 1
                continue
            result["elapsed_ms"] += elapsed
            key = ("zero_exit" if code == 0 else "nonzero_exit") if status == "finished" else status
            result["finished"] += status == "finished"
            result[key] += 1
    return result


def fixes(index):
    result = dict(reviewed=0, passed=0, failed=0, success_fraction=None)
    if index is None:
        return result
    doc, _ = read(index, 64 * 1024)
    require(type(doc) is dict and set(doc) == {"schema", "receipts"}
            and type(doc["schema"]) is int and doc["schema"] == 1
            and type(doc["receipts"]) is dict and len(doc["receipts"]) <= MAX_RECEIPTS)
    seen = set()
    keys = {"schema", "candidate_sha256", "baseline_sha256", "check_sha256",
            "baseline", "candidate"}
    for name, expected in doc["receipts"].items():
        require(FILE.fullmatch(name) and hex_digest(expected))
        receipt, digest = read(index.parent / name, 8192)
        require(digest == expected and type(receipt) is dict and set(receipt) == keys
                and type(receipt["schema"]) is int and receipt["schema"] == 1)
        candidate = receipt["candidate_sha256"]
        require(all(hex_digest(receipt[k]) for k in keys if k.endswith("_sha256"))
                and candidate != receipt["baseline_sha256"] and candidate not in seen
                and receipt["baseline"] == "failed"
                and receipt["candidate"] in ("passed", "failed"))
        seen.add(candidate)
        result[receipt["candidate"]] += 1
        result["reviewed"] += 1
    if result["reviewed"]:
        result["success_fraction"] = result["passed"] / result["reviewed"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-root", required=True, type=Path)
    parser.add_argument("--fix-index", type=Path)
    args = parser.parse_args()
    try:
        result = {"schema": 1, "invocations": audit(args.audit_root.absolute()),
                  "fixes": fixes(args.fix_index.absolute() if args.fix_index else None)}
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, RecursionError):
        print('{"error":"invalid_or_unreadable_input","schema":1}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
