#!/usr/bin/env python3
"""Compare three sequential copy paths with identical verification on Windows."""
import argparse
import ctypes
from ctypes import wintypes
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import tempfile
import time

from windows_copy_bench import digest


FAIL_IF_EXISTS = 0x1
NO_BUFFERING = 0x1000
ERROR_REQUEST_ABORTED = 1235
PROGRESS_CANCEL = 1
MODES = ("stream", "native-buffered", "native-unbuffered")


def native_copy(source, target, *, unbuffered=False, cancel=None):
    copy = ctypes.WinDLL("kernel32", use_last_error=True).CopyFileExW
    copy.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                     ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
    copy.restype = wintypes.BOOL
    flags = FAIL_IF_EXISTS | (NO_BUFFERING if unbuffered else 0)
    if not copy(str(source), str(target), cancel, None, None, flags):
        raise ctypes.WinError(ctypes.get_last_error())


def stream_copy(source, target):
    with source.open("rb") as read, target.open("xb") as write:
        shutil.copyfileobj(read, write, length=1024**2)


def copy_mode(mode, source, target):
    if mode == "stream":
        stream_copy(source, target)
    else:
        native_copy(source, target, unbuffered=mode == "native-unbuffered")


def safety_probe(source, root, expected):
    collision = root / "collision.stage"
    sentinel = b"do not overwrite"
    collision.write_bytes(sentinel)
    for mode in MODES:
        try:
            copy_mode(mode, source, collision)
        except FileExistsError:
            pass
        else:
            raise RuntimeError(f"{mode}: failed to reject existing destination")
        if collision.read_bytes() != sentinel:
            raise RuntimeError(f"{mode}: collision destination changed")

    counter = [0]

    @ctypes.WINFUNCTYPE(wintypes.DWORD, ctypes.c_longlong, ctypes.c_longlong,
                       ctypes.c_longlong, ctypes.c_longlong, wintypes.DWORD,
                       wintypes.DWORD, wintypes.HANDLE, wintypes.HANDLE, ctypes.c_void_p)
    def cancel(total, transferred, stream_size, stream_bytes, number, reason, src, dst, data):
        if 0 < transferred < total:
            counter[0] = transferred
            return PROGRESS_CANCEL
        return 0

    results = []
    for unbuffered in (False, True):
        counter[0] = 0
        pending = root / f"cancel-{unbuffered}.stage"
        try:
            native_copy(source, pending, unbuffered=unbuffered, cancel=cancel)
        except OSError as exc:
            if exc.winerror != ERROR_REQUEST_ABORTED:
                raise
        else:
            raise RuntimeError("Native path did not cancel before completion")
        if pending.exists() or not counter[0] or digest(source) != expected:
            raise RuntimeError("Cancellation did not remove only staging output")
        results.append({"unbuffered": unbuffered, "cancelled_after_bytes": counter[0]})
    return results


def timed_trial(mode, source, dest, expected):
    start = time.perf_counter()
    copy_mode(mode, source, dest)
    with dest.open("r+b") as stream:
        os.fsync(stream.fileno())
    copied = time.perf_counter()
    if digest(source) != expected or digest(dest) != expected:
        raise RuntimeError("Source or staged file failed independent SHA-256 readback")
    end = time.perf_counter()
    return {"copy_flush_seconds": copied - start, "verify_seconds": end - copied,
            "total_seconds": end - start}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--destination-root", type=Path,
                    help="Optional existing scratch parent; default is the system temp volume")
    ap.add_argument("--size-mib", type=int, choices=(8, 32), default=8)
    ap.add_argument("--safety-only", action="store_true")
    args = ap.parse_args()
    if os.name != "nt":
        ap.error("Windows is required")
    if args.destination_root and not args.destination_root.is_dir():
        ap.error("Destination root must be an existing directory")
    with tempfile.TemporaryDirectory(prefix="seq-copy-in-") as src, \
         tempfile.TemporaryDirectory(prefix="seq-copy-out-", dir=args.destination_root) as dst:
        source = Path(src) / "payload.bin"
        dest = Path(dst)
        if min(shutil.disk_usage(src).free, shutil.disk_usage(dst).free) < 256 * 1024**2:
            raise RuntimeError("Both scratch volumes need at least 256 MiB free")
        # Small deterministic data fixture, flushed before measurements.
        payload = random.Random(717).randbytes(args.size_mib * 1024**2)
        expected = hashlib.sha256(payload).hexdigest()
        with source.open("xb") as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
        del payload
        rows = []
        if not args.safety_only:
            for index, order in enumerate(itertools.permutations(MODES), 1):
                for mode in order:
                    target = dest / "trial.stage"
                    result = timed_trial(mode, source, target, expected)
                    rows.append({"trial": index, "mode": mode, **result})
                    target.unlink()
        safety = safety_probe(source, dest, expected)
    print(json.dumps({"schema": 1, "bytes": args.size_mib * 1024**2, "rows": rows,
                      "cancellation": safety,
                      "median_total_seconds": {m: statistics.median(
                          row["total_seconds"] for row in rows if row["mode"] == m)
                          for m in MODES} if rows else {}}, indent=2))


if __name__ == "__main__":
    main()
