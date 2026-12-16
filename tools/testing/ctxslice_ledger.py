"""Opt-in local context-size metrics; numbers are estimates, not billing usage."""

import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import stat
import sys

NAME = "index.jsonl"
LIMIT = 8 * 1024 * 1024
MODES = {"diff", "symbol", "errors", "packet"}
NUMBERS = ("raw_bytes", "emitted_bytes", "raw_tokens", "emitted_tokens",
           "elapsed_ms", "model_calls")
FIELDS = {"ts", "mode", "key", "cache_hit", *NUMBERS}


def timestamp(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError("invalid ledger timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() != timedelta(0):
        raise ValueError("expected a UTC ledger timestamp")
    return dt


def validated(event):
    if not isinstance(event, dict) or set(event) != FIELDS:
        raise ValueError("invalid ledger event schema")
    timestamp(event["ts"])
    if not isinstance(event["mode"], str) or event["mode"] not in MODES:
        raise ValueError("invalid ledger mode")
    if not isinstance(event["key"], str) or not re.fullmatch(r"[0-9a-f]{64}", event["key"]):
        raise ValueError("invalid ledger key")
    if type(event["cache_hit"]) is not bool:
        raise ValueError("invalid ledger cache flag")
    if any(type(event[k]) is not int or not 0 <= event[k] <= 2**53 for k in NUMBERS):
        raise ValueError("invalid ledger metrics")
    if event["model_calls"]:
        raise ValueError("ctxslice ledger cannot record model calls")
    return event


def ledger_path(directory):
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("expected an existing private cache directory")
    path = directory / NAME
    try:
        info = path.lstat()
    except FileNotFoundError:
        return path
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("ledger must be a regular file, not a reparse point")
    return path


def record(directory: Path, event: dict) -> None:
    """Append with one write; requires a private caller-validated directory."""
    line = (json.dumps(validated(event), separators=(",", ":")) + "\n").encode("ascii")
    path = ledger_path(directory)
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags | getattr(os, "O_NOFOLLOW", 0), 0o600), "ab", buffering=0) as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size + len(line) > LIMIT:
            raise ValueError("ledger is not a regular file or its size limit was reached")
        if handle.write(line) != len(line):
            raise OSError("short ledger write")


def ledger_rows(directory):
    path = ledger_path(directory)
    try:
        with path.open("rb") as stream:
            data = stream.read(LIMIT + 1)
    except FileNotFoundError:
        return []
    if len(data) > LIMIT:
        raise ValueError("ledger exceeds the 8 MiB read limit")
    return data.splitlines()


def summarize(directory, cutoff, group_by):
    buckets = defaultdict(list)
    buckets["all"] = []
    skipped = 0
    for line in ledger_rows(directory):
        try:
            if len(line) > 512:
                raise ValueError("oversized record")
            row = validated(json.loads(line))
            if cutoff is not None and timestamp(row["ts"]) < cutoff:
                continue
        except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
            skipped += 1
            continue
        buckets["all"].append(row)
        if group_by == "mode":
            buckets[row["mode"]].append(row)

    def totals(rows):
        raw = sum(row["raw_tokens"] for row in rows)
        emitted = sum(row["emitted_tokens"] for row in rows)
        hits = sum(row["cache_hit"] for row in rows)
        ratios = [(row["raw_tokens"] - row["emitted_tokens"]) / row["raw_tokens"]
                  for row in rows if row["raw_tokens"]]
        return dict(runs=len(rows), raw_tokens=raw, emitted_tokens=emitted,
                    saved_tokens=raw - emitted, cache_hits=hits,
                    cache_misses=len(rows) - hits, model_calls=0,
                    avg_compression=round(sum(ratios) / len(ratios), 6) if ratios else None)

    return {"schema": 1, "units": "estimated tokens, not model usage or billing",
            "skipped_records": skipped, "totals": totals(buckets.pop("all")),
            "groups": {key: totals(rows) for key, rows in sorted(buckets.items())}}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ctxstats", description=__doc__)
    parser.add_argument("--cache-dir", required=True, type=Path)
    parser.add_argument("--since", help="relative window, e.g. 7d or 12h")
    parser.add_argument("--group-by", choices=["mode"])
    args = parser.parse_args(argv)
    cutoff = None
    if args.since:
        match = re.fullmatch(r"([1-9][0-9]{0,3})([dh])", args.since)
        if not match:
            parser.error("--since must be a positive number of days or hours, e.g. 7d")
        hours = int(match[1]) * (24 if match[2] == "d" else 1)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    try:
        result = summarize(args.cache_dir, cutoff, args.group_by)
    except (ValueError, OSError) as exc:
        print(f"ctxstats: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
