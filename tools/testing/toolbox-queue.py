"""Run an approved queue of fixed read-only Toolbox checks."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import uuid

from toolbox_run_control import real_path, write_event

ENTRY = Path(__file__).with_name("toolbox-workers.py")
SPEC = importlib.util.spec_from_file_location("_toolbox_queue_workers", ENTRY)
W = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(W)
MAX_STAGES = 8
MAX_VALIDITY_SECONDS = 24 * 3600


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read_graph(path):
    doc = W.json_load(W.read_file(path, 32768, one_link=True))
    require(type(doc) is dict and set(doc) == {"schema", "expires_utc", "stages"}
            and type(doc["schema"]) is int and doc["schema"] == 1
            and type(doc["stages"]) is list and 0 < len(doc["stages"]) <= MAX_STAGES
            and type(doc["expires_utc"]) is str, "invalid queue manifest")
    expiry = datetime.strptime(doc["expires_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    remaining = (expiry - datetime.now(timezone.utc)).total_seconds()
    require(0 < remaining <= MAX_VALIDITY_SECONDS, "queue must expire within the next 24 hours")
    by_id = {}
    paths = set()
    for row in doc["stages"]:
        require(type(row) is dict and set(row) == {"id", "manifest", "needs", "estimate_seconds"}
                and type(row["id"]) is str and W.IDENT.fullmatch(row["id"])
                and row["id"] not in by_id and type(row["needs"]) is list
                and len(row["needs"]) <= MAX_STAGES
                and all(type(x) is str and W.IDENT.fullmatch(x) for x in row["needs"])
                and len(set(row["needs"])) == len(row["needs"])
                and type(row["estimate_seconds"]) is int and 1 <= row["estimate_seconds"] <= 60,
                "invalid or repeated queue stage")
        name = W.relative(row["manifest"])
        require(name.casefold() not in paths, "a worker manifest may appear only once")
        paths.add(name.casefold())
        by_id[row["id"]] = row
    for row in by_id.values():
        require(all(dep in by_id and dep != row["id"] for dep in row["needs"]), "unknown dependency")
    ordered = []
    while len(ordered) < len(by_id):
        prior = {s["id"] for s in ordered}
        next_stage = next((row for row in by_id.values()
                           if row["id"] not in prior and set(row["needs"]) <= prior), None)
        require(next_stage is not None, "queue has a dependency cycle")
        ordered.append(next_stage)
    return expiry, ordered


def worker_args(root, row, cache):
    man = real_path(root / W.relative(row["manifest"]))
    require(root in man.parents, "worker manifest must be in the approved project")
    req = W.load_request(man)
    require(len(req["jobs"]) <= W.MAX_WORKERS and all(job["kind"] in W.PURE for job in req["jobs"]),
            "each queue stage needs at most four fixed read-only checks")
    arg = SimpleNamespace(root=root, manifest=man, cache_dir=cache,
                          receipt_dir=None, workers=len(req["jobs"]))
    approved = W.prepare(arg)
    require(len(approved[3]["jobs"]) == arg.workers
            and all(job["kind"] in W.PURE for job in approved[3]["jobs"]),
            "worker manifest changed during review")
    # Describe the exact validated request that supplied the approval hash.
    checks = [{"kind": job["kind"], "file": job["options"]["file"]}
              for job in approved[3]["jobs"]]
    return arg, approved[-1], checks


def prepare(args):
    root = real_path(args.root, directory=True)
    state = real_path(args.state_dir, directory=True)
    cache = real_path(args.cache_dir, directory=True) if args.cache_dir else None
    require(state != root and root not in state.parents,
            "queue state must be outside the project")
    require(not cache or (state != cache and state not in cache.parents and cache not in state.parents),
            "cache and queue state must be separate")
    expiry, order = read_graph(args.manifest)
    work = {row["id"]: worker_args(root, row, cache) for row in order}
    graph = [{"id": row["id"], "needs": row["needs"], "worker_plan": work[row["id"]][1],
              "estimate_seconds": row["estimate_seconds"]} for row in order]
    plan = {"schema": 1, "status": "planned", "originals_modified": False,
            "model_called": False, "estimated_seconds": sum(row["estimate_seconds"] for row in order),
            "expires_utc": expiry.strftime("%Y-%m-%dT%H:%M:%SZ"), "stages": graph}
    plan["plan_sha256"] = W.sha(W.canonical({**plan, "root": str(root), "state": str(state),
                                            "cache": str(cache) if cache else None,
                                            "runner": W.sha(W.read_file(ENTRY, 131072))}))
    if args.show_checks:
        # Presentation only. Neither approval nor receipts include these fields.
        for row in graph:
            row["checks"] = work[row["id"]][2]
    return plan, state, work, expiry


def windows_process(pid):
    """Observe one process handle; never use a separate PID lookup for its start time."""
    if sys.platform != "win32":
        return "unavailable", None
    import ctypes
    from ctypes import wintypes as wt
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
    k.OpenProcess.restype = wt.HANDLE
    k.GetProcessTimes.argtypes = (wt.HANDLE,) + (ctypes.POINTER(wt.FILETIME),) * 4
    k.GetProcessTimes.restype = wt.BOOL
    k.WaitForSingleObject.argtypes = (wt.HANDLE, wt.DWORD)
    k.WaitForSingleObject.restype = wt.DWORD
    k.CloseHandle.argtypes = (wt.HANDLE,)
    k.CloseHandle.restype = wt.BOOL
    handle = k.OpenProcess(0x1000 | 0x100000, False, pid)  # query limited + synchronize
    if not handle:
        return ("not_observed" if ctypes.get_last_error() == 87 else "unavailable"), None
    try:
        times = [wt.FILETIME() for _ in range(4)]
        if not k.GetProcessTimes(handle, *(ctypes.byref(v) for v in times)):
            return "unavailable", None
        start = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        wait = k.WaitForSingleObject(handle, 0)
        return {0: "exited", 258: "running"}.get(wait, "unavailable"), start
    finally:
        k.CloseHandle(handle)


def inspect_lease(state):
    state = real_path(state, directory=True)
    lease = state / "queue.running"
    out = {"schema": 1, "status": "leave_in_place", "lease_modified": False,
           "recovery": "No automatic removal. Use a new private state directory for unrelated work."}
    try:
        lease.lstat()
    except FileNotFoundError:
        return {**out, "status": "not_observed", "reason": "no lease at time of inspection"}
    try:
        data = W.read_file(real_path(lease), 2048, one_link=True)
        if re.fullmatch(rb"queue-[a-f0-9]{32}\.json\r?\n", data):
            return {**out, "owner": "unknown", "reason": "legacy lease has no process identity"}
        item = W.json_load(data)
        require(type(item) is dict and set(item) == {"schema", "receipt", "pid", "windows_start"}
                and type(item["schema"]) is int and item["schema"] == 2
                and type(item["receipt"]) is str
                and re.fullmatch(r"queue-[a-f0-9]{32}\.json", item["receipt"])
                and type(item["pid"]) is int and 0 < item["pid"] < 2**32
                and (item["windows_start"] is None or
                     type(item["windows_start"]) is int and 0 < item["windows_start"] < 2**64),
                "unsupported lease format")
    except (OSError, ValueError, TypeError, RecursionError):
        return {**out, "owner": "unknown", "reason": "lease could not be read or was changed"}
    if item["windows_start"] is None:
        return {**out, "owner": "unknown", "reason": "lease has no Windows process start identity"}
    status, start = windows_process(item["pid"])
    if status == "running" and start == item["windows_start"]:
        return {**out, "owner": "matching_local_process_observed"}
    if status == "running" and start != item["windows_start"]:
        return {**out, "owner": "not_observed", "reason": "current PID has a different start time"}
    if status in ("exited", "not_observed"):
        return {**out, "owner": "not_observed", "reason": "matching running process not found"}
    return {**out, "owner": "unknown", "reason": "process identity could not be confirmed"}


def execute(plan, state, work, expiry):
    # One approved queue at a time in a private state directory. Never clear
    # an existing lease: it might be another run or require recovery.
    lease = state / "queue.running"
    receipt = "queue-" + uuid.uuid4().hex + ".json"
    with lease.open("x", encoding="ascii") as slot:
        _, started = windows_process(os.getpid())
        json.dump({"schema": 2, "receipt": receipt, "pid": os.getpid(), "windows_start": started},
                  slot, sort_keys=True)
        slot.write("\n")
    elapsed = time.monotonic()
    seen = {}
    rows = []
    try:
        for row in plan["stages"]:
            name = row["id"]
            arg, approved, _ = work[name]
            item = {"id": name, "status": "not_run", "cached_checks": 0, "elapsed_ms": 0}
            row_start = time.monotonic()
            if datetime.now(timezone.utc) >= expiry:
                item["status"] = "expired"
            elif all(seen[dep] == "passed" for dep in row["needs"]):
                params = [str(arg.manifest), "--root", str(arg.root), "--workers", str(arg.workers),
                          "--execute", "--approve-sha256", approved]
                if arg.cache_dir:
                    params += ["--cache-dir", str(arg.cache_dir)]
                memory = io.StringIO()
                with redirect_stdout(memory):
                    result = W.main(params)
                output = json.loads(memory.getvalue())
                item["status"] = "passed" if result == 0 else "failed"
                item["cached_checks"] = sum(job.get("cached") is True for job in output.get("jobs", []))
            item["elapsed_ms"] = round((time.monotonic() - row_start) * 1000)
            seen[name] = item["status"]
            rows.append(item)
        stale = False
        for arg, prefix, _ in work.values():
            try:
                stale |= W.prepare(arg)[-1] != prefix
            except (OSError, ValueError):
                stale = True
        result = {"schema": 1, "plan_sha256": plan["plan_sha256"], "originals_modified": False,
                  "model_called": False, "status": "stale" if stale else
                  ("passed" if all(s == "passed" for s in seen.values()) else "failed"),
                  "elapsed_ms": round((time.monotonic() - elapsed) * 1000), "stages": rows}
        write_event(state / receipt, result)
        return {**result, "receipt": receipt}
    finally:
        lease.unlink()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path, nargs="?")
    p.add_argument("--root", type=Path)
    p.add_argument("--inspect-lease", action="store_true")
    p.add_argument("--state-dir", type=Path, required=True)
    p.add_argument("--cache-dir", type=Path)
    p.add_argument("--show-checks", action="store_true",
                   help="include check types and relative file names in a preview only")
    p.add_argument("--execute", action="store_true")
    p.add_argument("--approve-sha256")
    args = p.parse_args()
    try:
        if args.inspect_lease:
            require(args.manifest is None and args.root is None and args.cache_dir is None
                    and not args.execute and not args.show_checks and args.approve_sha256 is None,
                    "lease inspection accepts only --state-dir")
            print(json.dumps(inspect_lease(args.state_dir), sort_keys=True))
            return 0
        require(args.manifest is not None and args.root is not None,
                "a manifest and --root are required for queue planning")
        require(not args.show_checks or (not args.execute and args.approve_sha256 is None),
                "--show-checks is valid only for preview without approval")
        try:
            plan, state, work, expiry = prepare(args)
        except (OSError, ValueError, RecursionError, TypeError):
            if args.show_checks:
                # An OS error can contain an absolute path. Do not emit it.
                raise ValueError("could not validate queue preview inputs") from None
            raise
        if args.execute:
            require(args.approve_sha256 == plan["plan_sha256"], "approved queue plan does not match")
            result = execute(plan, state, work, expiry)
            print(json.dumps(result, sort_keys=True))
            return 0 if result["status"] == "passed" else 1
        require(args.approve_sha256 is None, "approval is valid only with --execute")
        print(json.dumps(plan, sort_keys=True))
        return 0
    except (OSError, ValueError, RecursionError, TypeError) as exc:
        error = "queue state is busy or needs review" if isinstance(exc, FileExistsError) else str(exc)
        print(json.dumps({"schema": 1, "status": "refused", "error": error,
                          "originals_modified": False, "model_called": False}, sort_keys=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
