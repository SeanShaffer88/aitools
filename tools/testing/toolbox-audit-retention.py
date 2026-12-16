"""Inventory Toolbox audit files and preview retention without changing them."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat

RUN = re.compile(r"run-[0-9a-f]{32}\Z")
CHILD = re.compile(r"(child-[0-9a-f]{32})-(start|finish)\.json\Z")
KNOWN = {"start.json", "finish.json", "prompt.json", "prompt-refused.json"}
LIMIT_ROOT = 4096
LIMIT_FILES = 512
LIMIT_RECORD = 8192
DAY = 86400


def plain(info, mode):
    return mode(info.st_mode) and not getattr(info, "st_file_attributes", 0) & 1024


def read_record(path, kind):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError
            out[key] = value
        return out

    before = path.lstat()
    if not plain(before, stat.S_ISREG) or before.st_nlink != 1:
        raise ValueError
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        if not plain(info, stat.S_ISREG) or info.st_nlink != 1 or not os.path.samestat(info, before):
            raise ValueError
        data = stream.read(LIMIT_RECORD + 1)
    if len(data) > LIMIT_RECORD:
        raise ValueError
    doc = json.loads(data, object_pairs_hook=unique)
    if type(doc) is not dict or doc.get("kind") != kind:
        raise ValueError
    stamp = datetime.fromisoformat(doc["at"])
    if stamp.tzinfo is None:
        raise ValueError
    if kind == "tool-finish" and (doc.get("status") not in ("finished", "refused", "timed_out", "started")
            or type(doc.get("exit_code")) is not int
            or type(doc.get("elapsed_ms")) is not int or doc["elapsed_ms"] < 0):
        raise ValueError
    if kind == "tool-finish" and doc["status"] == "started":
        raise ValueError
    return stamp.timestamp()


def inspect(path, now):
    files = {}
    children = {}
    sizes = 0
    unexpected = 0
    with os.scandir(path) as rows:
        for row in rows:
            if len(files) + unexpected >= LIMIT_FILES:
                raise ValueError
            child = CHILD.fullmatch(row.name)
            info = Path(row.path).lstat()
            if not plain(info, stat.S_ISREG) or info.st_nlink != 1:
                unexpected += 1
                continue
            sizes += info.st_size
            if row.name not in KNOWN and not child:
                unexpected += 1
                continue
            files[row.name] = info.st_mtime
            if child:
                children.setdefault(child[1], set()).add(child[2])
    if unexpected:
        return "unexpected", sizes, None, unexpected
    if "start.json" not in files or "finish.json" not in files or any(
            sides != {"start", "finish"} for sides in children.values()):
        return "incomplete", sizes, None, 0
    try:
        start = read_record(path / "start.json", "tool-start")
        finish = read_record(path / "finish.json", "tool-finish")
        recent = max(path.stat().st_mtime, *files.values(), finish)
        if start > finish or recent > now:
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return "unexpected", sizes, None, 0
    return "completed", sizes, recent, 0


def inventory(root, days, keep, plan):
    for parent in reversed([root, *root.parents]):
        if not plain(parent.lstat(), stat.S_ISDIR):
            raise ValueError
    now = datetime.now(timezone.utc).timestamp()
    counts = dict(completed=0, incomplete=0, unexpected=0)
    total = 0
    unexpected_entries = 0
    completed = []
    with os.scandir(root) as entries:
        for i, entry in enumerate(entries):
            if i >= LIMIT_ROOT:
                raise ValueError
            if not RUN.fullmatch(entry.name) or not plain(entry.stat(follow_symlinks=False), stat.S_ISDIR):
                unexpected_entries += 1
                continue
            category, size, recent, unknown = inspect(Path(entry.path), now)
            counts[category] += 1
            unexpected_entries += unknown
            total += size
            if category == "completed":
                completed.append((recent, entry.name, size))
    completed.sort(reverse=True)
    cutoff = now - days * DAY
    eligible = [(run, size) for recent, run, size in completed[keep:] if recent <= cutoff]
    report = {"schema": 1, "runs": counts, "unexpected_entries": unexpected_entries,
              "known_run_file_bytes": total, "oldest_completed_age_days":
              int((now - completed[-1][0]) // DAY) if completed else None,
              "retention": {"minimum_age_days": days, "keep_newest_completed": keep,
                            "candidate_count": len(eligible),
                            "candidate_bytes": sum(size for _, size in eligible)},
              "deleted": False}
    if plan:
        report["candidate_run_ids"] = [run for run, _ in reversed(eligible)]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-root", required=True, type=Path)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--keep-newest", type=int, default=100)
    parser.add_argument("--plan", action="store_true", help="include opaque candidate run IDs")
    args = parser.parse_args()
    if not 1 <= args.days <= 3650 or not 0 <= args.keep_newest <= LIMIT_ROOT:
        parser.error("expected 1 to 3650 days and 0 to 4096 recent runs")
    try:
        root = args.audit_root.absolute()
        if ".." in root.parts:
            raise ValueError
        print(json.dumps(inventory(root, args.days, args.keep_newest, args.plan), sort_keys=True))
        return 0
    except (OSError, ValueError, OverflowError, RecursionError):
        print('{"schema":1,"error":"invalid_unreadable_or_over_limit","deleted":false}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
