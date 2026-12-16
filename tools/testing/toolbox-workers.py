"""Run approved, fixed Toolbox jobs in separate local worker processes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import time
import uuid

sys.dont_write_bytecode = True
from toolbox_run_control import audited_external, digest_file, real_path, write_event

VERSION = 1
MAX_BYTES = 65536
MAX_JOBS = 16
MAX_WORKERS = 4
MAX_INPUT = 32768
MAX_RESULT = 128 * 1024
PURE = {"text-check", "python-parse"}
KINDS = PURE | {"text-proposal"}
IDENT = re.compile(r"[a-z][a-z0-9-]{0,47}\Z")
DEV = re.compile(r"(?i)(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|\Z)")
WORKER = Path(__file__).resolve().with_name("toolbox_worker_builtin.py")


def canonical(data):
    return json.dumps(data, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode("ascii")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate field in JSON")
        result[key] = value
    return result


def json_load(raw):
    return json.loads(raw, object_pairs_hook=pairs)


def read_file(path, limit, *, one_link=False):
    path = real_path(path)
    with path.open("rb") as stream:
        first = os.fstat(stream.fileno())
        if (not stat.S_ISREG(first.st_mode) or first.st_size > limit
                or (one_link and first.st_nlink != 1)):
            raise ValueError("input is too large, linked, or not a regular file")
        raw = stream.read(limit + 1)
        last = os.fstat(stream.fileno())
    if len(raw) > limit or len(raw) != first.st_size or last.st_mtime_ns != first.st_mtime_ns:
        raise ValueError("input changed during the read or exceeded its limit")
    return raw


def relative(path):
    if type(path) is not str or not path or len(path) > 240:
        raise ValueError("every input needs a short relative file name")
    parts = path.split("/")
    if any(
        not p or p in {".", ".."} or p.endswith((" ", ".")) or DEV.match(p)
        or p.casefold() in {".git", ".ssh", ".aws", "secrets", "credentials"}
        or any(ord(c) < 32 or ord(c) == 127 or c in '\\:<>|?*"' for c in p) for p in parts
    ):
        raise ValueError("a path is unsafe or denied")
    leaf = parts[-1].casefold()
    if leaf.startswith(".env") or PurePosixPath(leaf).suffix in {".pem", ".key", ".pfx", ".p12"}:
        raise ValueError("a sensitive file is denied")
    return path


def load_request(manifest):
    request = json_load(read_file(manifest, MAX_BYTES))
    if (type(request) is not dict or set(request) != {"schema", "allow", "jobs"}
            or type(request["schema"]) is not int or request["schema"] != VERSION
            or type(request["allow"]) is not list or not 1 <= len(request["allow"]) <= MAX_JOBS
            or type(request["jobs"]) is not list or not 1 <= len(request["jobs"]) <= MAX_JOBS):
        raise ValueError("invalid job manifest")
    names = [relative(p) for p in request["allow"]]
    if len({p.casefold() for p in names}) != len(names):
        raise ValueError("repeated or ambiguous input names")
    access = {}
    ids = set()
    for item in request["jobs"]:
        if (type(item) is not dict or set(item) != {"id", "kind", "options"}
                or type(item["id"]) is not str or not IDENT.fullmatch(item["id"])
                or item["id"] in ids or type(item["kind"]) is not str or item["kind"] not in KINDS
                or type(item["options"]) is not dict):
            raise ValueError("invalid worker job")
        ids.add(item["id"])
        kind = item["kind"]
        options = item["options"]
        keys = {"file"} | ({"kind", "text"} if kind == "text-check" else {"old", "new"}
                          if kind == "text-proposal" else set())
        if set(options) != keys or any(type(v) is not str or len(v) > 4096 or "\0" in v
                                      for v in options.values()):
            raise ValueError("invalid worker options")
        if kind == "text-check" and (options["kind"] not in {"once", "absent"} or not options["text"]):
            raise ValueError("invalid text check")
        if kind == "text-proposal" and not options["old"]:
            raise ValueError("a proposal requires a nonempty exact anchor")
        name = relative(options["file"])
        if name not in names:
            raise ValueError("job input is not on the approved file list")
        if kind == "python-parse" and not name.casefold().endswith(".py"):
            raise ValueError("the parser job requires a .py input")
        exclusive = kind == "text-proposal"
        key = name.casefold()
        if key in access and (exclusive or access[key]):
            raise ValueError("the jobs have conflicting file access")
        access[key] = exclusive
    return request


def prepare(args):
    root = real_path(args.root, directory=True)
    cache = real_path(args.cache_dir, directory=True) if args.cache_dir else None
    receipts = real_path(args.receipt_dir, directory=True) if args.receipt_dir else None
    for outside in (cache, receipts):
        if outside and (outside == root or root in outside.parents):
            raise ValueError("the cache and receipt folders must be outside the project")
    if cache and receipts and (cache == receipts or cache in receipts.parents or receipts in cache.parents):
        raise ValueError("cache and receipt folders must be separate")
    request = load_request(args.manifest)
    snapshots = {}
    object_ids = set()
    for job in request["jobs"]:
        path = job["options"]["file"]
        if path in snapshots:
            continue
        full = real_path(root / path)
        if root not in full.parents:
            raise ValueError("job path is outside the project")
        info = full.stat()
        identity = (info.st_dev, info.st_ino)
        if info.st_ino and identity in object_ids:
            raise ValueError("two inputs refer to the same file")
        object_ids.add(identity)
        raw = read_file(full, MAX_INPUT, one_link=True)
        if b"\0" in raw:
            raise ValueError("binary input is not permitted")
        raw.decode("utf-8", errors="strict")
        snapshots[path] = raw
    worker_pin = digest_file(real_path(str(WORKER)))
    python_pin = digest_file(real_path(str(Path(sys.executable).resolve())))
    checked = {p: sha(raw) for p, raw in snapshots.items()}
    source = str(root)
    digest = sha(canonical({"version": VERSION, "root": source, "manifest": request, "inputs": checked,
                            "worker": worker_pin, "python": python_pin, "workers": args.workers,
                            "cache": str(cache) if cache else None,
                            "receipts": str(receipts) if receipts else None}))
    return root, cache, receipts, request, snapshots, checked, worker_pin, python_pin, digest


def validated(out, job, code):
    if (type(out) is not dict or set(out) != {"schema", "status", "kind", "detail", "proposal"}
            or type(out["schema"]) is not int or out["schema"] != VERSION or out["kind"] != job["kind"]
            or type(out["detail"]) is not str or len(out["detail"]) > 512
            or out["status"] != {0: "passed", 1: "failed", 2: "refused"}.get(code)):
        raise ValueError("invalid worker result")
    proposal = out["proposal"]
    if out["status"] == "passed" and job["kind"] == "text-proposal":
        if (type(proposal) is not dict or set(proposal) != {"file", "text"}
                or proposal["file"] != job["options"]["file"] or type(proposal["text"]) is not str
                or "\0" in proposal["text"] or len(proposal["text"].encode()) > MAX_INPUT + 8192):
            raise ValueError("worker proposal is outside its allowed file or size")
    elif proposal is not None:
        raise ValueError("worker result has an unexpected proposal")
    return out


def cache_hit(path, key, job):
    try:
        data = json_load(read_file(path, MAX_RESULT, one_link=True))
        if (type(data) is dict and set(data) == {"schema", "key", "result", "result_sha256"}
                and data["schema"] == VERSION and data["key"] == key
                and data["result_sha256"] == sha(canonical(data["result"]))):
            return validated(data["result"], job, 0)
    except (OSError, ValueError, RecursionError, TypeError):
        pass
    return None


def launch(job, root, cache, snapshots, checked, worker_pin, python_pin):
    name = job["options"]["file"]
    key = sha(canonical({"version": VERSION, "root": str(root), "kind": job["kind"],
                         "options": job["options"], "sha": checked[name],
                         "worker": worker_pin, "python": python_pin}))
    path = cache / (key + ".json") if cache and job["kind"] in PURE else None
    start = time.monotonic()
    def row(status, detail, proposal=None, *, cached=False):
        return {"id": job["id"], "kind": job["kind"], "status": status, "detail": detail,
                "proposal": proposal, "cached": cached,
                "elapsed_ms": round((time.monotonic() - start) * 1000)}
    if path:
        previous = cache_hit(path, key, job)
        if previous is not None:
            return row("passed", previous["detail"], cached=True)
    payload = canonical({"schema": VERSION, "kind": job["kind"], "options": job["options"],
                         "inputs": {name: snapshots[name].decode("utf-8", errors="strict")}})
    if len(payload) > MAX_RESULT:
        return row("refused", "serialized worker input exceeds the limit")
    interpreter = Path(sys.executable).resolve()
    command = [str(interpreter), "-I", "-B", str(WORKER)]
    env = {k: v for k, v in os.environ.items() if k.upper() in
           {"SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "SYSTEMDRIVE"}}
    try:
        with tempfile.TemporaryDirectory(prefix="toolbox-worker-") as empty:
            with audited_external(command, cwd=empty) as audit:
                try:
                    result = subprocess.run(command, input=payload, cwd=empty, env=env,
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                            timeout=8, check=False)
                except subprocess.TimeoutExpired:
                    audit.update(status="timed_out", exit_code=124)
                    return row("failed", "worker reached its time limit")
                audit.update(status="finished", exit_code=result.returncode)
        if len(result.stdout) > MAX_RESULT:
            return row("refused", "worker response exceeds the limit")
        checked_out = validated(json_load(result.stdout), job, result.returncode)
        return row(checked_out["status"], checked_out["detail"], checked_out["proposal"])
    except (OSError, ValueError, TypeError, RecursionError):
        return row("refused", "worker could not run or rejected its input")


def save_receipts(directory, root, request, results, hashes, worker_pin, python_pin, outcome):
    # The standalone validator accepts flat file names. Do not make a receipt for
    # a source path it cannot verify, or export any model text or proposed edit.
    eligible = [(job, row) for job, row in zip(request["jobs"], results)
                if job["kind"] in PURE and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,119}",
                                                        job["options"]["file"])]
    if not eligible:
        return None
    run_dir = directory / ("workers-" + uuid.uuid4().hex)
    run_dir.mkdir(mode=0o700)
    for part in ("outputs", "requests", "receipts"):
        (run_dir / part).mkdir(mode=0o700)
    for job, row in eligible:
        name = job["options"]["file"]
        output_name = "result-" + job["id"] + ".json"
        if name.casefold() == output_name.casefold():
            output_name = "check-" + job["id"] + ".json"
        tool = {"name": "worker/" + job["kind"], "version": str(VERSION),
                "sha256": sha(canonical({"worker": worker_pin, "python": python_pin,
                                         "options": job["options"]}))}
        identity = "workspace:" + sha(canonical(str(root)))[:24]
        state = row["status"] if outcome == "review_only" else (
            "failed" if row["status"] == "failed" else "not_run")
        result_path = run_dir / "outputs" / output_name
        write_event(result_path, {"schema": VERSION, "status": state, "cached": row["cached"],
                                  "kind": row["kind"]})
        description = {"schema": VERSION, "source": identity, "tool": tool,
                       "inputs": {name: hashes[name]}, "output": output_name,
                       "effects": "read_only"}
        write_event(run_dir / "requests" / (job["id"] + ".json"), description)
        write_event(run_dir / "receipts" / (job["id"] + ".json"),
                    {**description, "output": {"name": output_name, "sha256": digest_file(result_path)},
                     "status": state, "duration_ms": row["elapsed_ms"]})
    return str(run_dir)


def cache_can_add(directory, path):
    if path.exists():
        return False
    with os.scandir(directory) as listing:
        for i, _ in enumerate(listing):
            if i >= 511:
                return False
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--workers", type=int, choices=range(1, MAX_WORKERS + 1), default=1)
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--receipt-dir", type=Path)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--approve-sha256")
    args = parser.parse_args(argv)
    try:
        root, cache, receipts, request, snapshots, hashes, worker_pin, python_pin, digest = prepare(args)
        output = {"schema": VERSION, "status": "planned", "plan_sha256": digest,
                  "inputs_sha256": hashes, "worker_sha256": worker_pin, "workers": args.workers,
                  "originals_modified": False, "model_called": False,
                  "jobs": [{"id": x["id"], "kind": x["kind"], "file": x["options"]["file"]}
                           for x in request["jobs"]]}
        if not args.execute:
            if args.approve_sha256:
                raise ValueError("use approval only with --execute")
            print(json.dumps(output, ensure_ascii=True))
            return 0
        if args.approve_sha256 != digest:
            raise ValueError("approved plan does not match; no worker was started")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(launch, job, root, cache, snapshots, hashes, worker_pin, python_pin)
                       for job in request["jobs"]]
            results = [future.result() for future in futures]
        outcome = "review_only"
        unchanged = True
        for name, before in hashes.items():
            try:
                unchanged &= sha(read_file(root / name, MAX_INPUT, one_link=True)) == before
            except (ValueError, OSError):
                unchanged = False
        if not unchanged:
            outcome = "stale"
        elif (any(row["status"] != "passed" for row in results)
              or sum(len(canonical(row["proposal"])) for row in results) > MAX_RESULT):
            outcome = "discarded"
        if outcome != "review_only":
            for row in results:
                row["proposal"] = None
        elif cache:
            for job, row in zip(request["jobs"], results):
                if job["kind"] not in PURE or row["cached"]:
                    continue
                name = job["options"]["file"]
                key = sha(canonical({"version": VERSION, "root": str(root), "kind": job["kind"],
                                     "options": job["options"], "sha": hashes[name],
                                     "worker": worker_pin, "python": python_pin}))
                value = {k: row[k] for k in ("status", "detail", "kind", "proposal")}
                value["schema"] = VERSION
                try:
                    location = cache / (key + ".json")
                    if cache_can_add(cache, location):
                        write_event(location, {"schema": VERSION, "key": key,
                                    "result": value, "result_sha256": sha(canonical(value))})
                except OSError:
                    # Cache availability never changes the check outcome.
                    pass
        output.update(status=outcome, jobs=results)
        if receipts:
            try:
                output["receipt_folder"] = save_receipts(receipts, root, request, results, hashes,
                                                         worker_pin, python_pin, outcome)
            except (OSError, ValueError):
                output["receipt_error"] = "could not save all check receipts"
        print(json.dumps(output, ensure_ascii=True))
        return 0 if outcome == "review_only" else 1
    except (OSError, ValueError, RecursionError, TypeError) as exc:
        print(json.dumps({"schema": VERSION, "status": "refused", "reason": str(exc),
                          "originals_modified": False, "model_called": False}, ensure_ascii=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
