"""Inspect a trusted Toolbox worker cache without running checks or changing files."""
import argparse
import importlib.util
import itertools
import json
import os
from pathlib import Path
import re
import stat
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
ENTRY = Path(__file__).with_name("toolbox-workers.py")
SPEC = importlib.util.spec_from_file_location("_toolbox_cache_workers", ENTRY)
W = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(W)
MAX_SCAN = 256
KEY = re.compile(r"[a-f0-9]{64}\.json\Z")


def classify(path, expected):
    if not KEY.fullmatch(path.name):
        return "unknown"
    try:
        # Do not follow links or read arbitrary directory content.
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
                getattr(info, "st_file_attributes", 0) & 0x400):
            return "unknown"
        try:
            data = W.json_load(W.read_file(path, W.MAX_RESULT, one_link=True))
        except OSError:
            return "unknown"
        if type(data) is not dict or "schema" not in data:
            return "corrupt"
        if type(data["schema"]) is not int or data["schema"] != W.VERSION:
            return "unknown"
        key = path.stem
        if (set(data) != {"schema", "key", "result", "result_sha256"}
                or data["key"] != key or data["result_sha256"] != W.sha(W.canonical(data["result"]))):
            return "corrupt"
        result = data["result"]
        if type(result) is not dict or result.get("kind") not in W.PURE:
            return "corrupt"
        W.validated(result, expected.get(key, {"kind": result["kind"]}), 0)
        return "usable" if key in expected else "stale"
    except (ValueError, RecursionError, TypeError):
        return "corrupt"
    except OSError:
        return "unknown"


def inspect(args):
    cfg = SimpleNamespace(root=args.root, manifest=args.manifest, cache_dir=args.cache_dir,
                          workers=1, receipt_dir=None)
    root, cache, _, req, _, hashes, worker, python, snapshot = W.prepare(cfg)
    expected = {}
    for job in req["jobs"]:
        if job["kind"] in W.PURE:
            name = job["options"]["file"]
            key = W.sha(W.canonical({"version": W.VERSION, "root": str(root), "kind": job["kind"],
                                     "options": job["options"], "sha": hashes[name],
                                     "worker": worker, "python": python}))
            expected[key] = job
    counts = dict.fromkeys(("usable", "stale", "corrupt", "unknown"), 0)
    with os.scandir(cache) as entries:
        for idx, entry in enumerate(itertools.islice(entries, MAX_SCAN + 1)):
            if idx >= MAX_SCAN:
                return result("partial", {"usable": 0, "stale": 0, "corrupt": 0, "unknown": 0})
            status = classify(Path(entry.path), expected)
            counts[status] += 1
    if W.prepare(cfg)[-1] != snapshot:
        return result("inputs_changed", dict.fromkeys(counts, 0))
    return result("inspected", counts)


def result(status, counts):
    return {"schema": 1, "status": status, "counts": counts, "changes_made": False,
            "checks_executed": False, "certifies_pass": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--cache-dir", type=Path, required=True)
    try:
        report = inspect(p.parse_args())
    except (OSError, ValueError, TypeError, RecursionError):
        report = result("refused", dict.fromkeys(("usable", "stale", "corrupt", "unknown"), 0))
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "inspected" else 2


if __name__ == "__main__":
    sys.exit(main())
