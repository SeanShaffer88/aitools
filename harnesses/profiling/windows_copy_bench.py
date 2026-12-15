#!/usr/bin/env python3
"""Bounded Windows file-copy benchmark with independent content checks."""
import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def snapshot(root):
    result = {}
    for path in root.iterdir():
        meta = path.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_file_attributes & 1024:
            raise ValueError(f"Unexpected nonregular output: {path.name}")
        result[path.name] = digest(path)
    return result


def trial(command, dest, expected, engine, timeout, cwd):
    start = time.perf_counter()
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            cwd=cwd, timeout=timeout, check=False)
    copied = time.perf_counter()
    status_ok = 0 <= result.returncode < 8 if engine == "robocopy" else result.returncode == 0
    if not status_ok:
        raise RuntimeError(f"{engine} exited with code {result.returncode}")
    actual = snapshot(dest)
    if actual != expected:
        raise ValueError(f"{engine} did not produce the exact expected filenames and SHA-256 digests")
    return {"copy_process_seconds": round(copied - start, 6),
            "independent_verify_seconds": round(time.perf_counter() - copied, 6),
            "exit_code": result.returncode,
            "files_verified": len(actual)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path, help="Optional trusted candidate executable")
    parser.add_argument("--runs", type=int, choices=range(1, 7), default=2, metavar="1..6")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=4, metavar="1..16")
    parser.add_argument("--profile", choices=("small", "large", "mixed"), default="mixed")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Run this harness on Windows with stock Robocopy.")
    robo = Path(os.environ["SystemRoot"]) / "System32" / "robocopy.exe"
    candidate = args.candidate.resolve(strict=True) if args.candidate else None
    if candidate and (candidate.suffix.lower() != ".exe" or not candidate.is_file()):
        parser.error("Supply the path of a trusted candidate .exe.")
    # No user data. Keep each trial below 48 MiB and never accumulate output across runs.
    profiles = {"small": (8192,) * 256, "large": (12 * 1024**2,) * 4,
                "mixed": (8192,) * 128 + (4 * 1024**2,) * 4}
    sizes = profiles[args.profile]
    rows = []
    with tempfile.TemporaryDirectory(prefix="copy-bench-") as work:
        root = Path(work)
        if shutil.disk_usage(root).free < 256 * 1024**2:
            raise RuntimeError("The temporary volume needs at least 256 MiB free.")
        source = root / "source"
        source.mkdir()
        rng = random.Random(13017)
        files = [source / f"sample {i:04}.bin" for i in range(len(sizes))]
        expected = {}
        for path, size in zip(files, sizes):
            payload = rng.randbytes(size)
            path.write_bytes(payload)
            expected[path.name] = hashlib.sha256(payload).hexdigest()
        for run in range(args.runs):
            order = ["robocopy", "candidate"] if candidate else ["robocopy"]
            if run % 2:
                order.reverse()
            for engine in order:
                with tempfile.TemporaryDirectory(dir=root, prefix="destination-") as temp:
                    dest = Path(temp)
                    if engine == "robocopy":
                        cmd = [robo, source, dest, "/COPY:DAT", "/R:0", "/W:0", "/XJ",
                               f"/MT:{args.workers}", "/NFL", "/NDL", "/NP", "/NJH", "/NJS"]
                    else:
                        manifest = root / "queue.json"
                        manifest.write_text(json.dumps({"files": [str(p) for p in files],
                                                        "destinations": [str(dest)]}), encoding="utf-8")
                        cmd = [candidate, manifest, "--workers", str(args.workers)]
                    row = trial(cmd, dest, expected, engine, 60, root)
                    rows.append({"run": run + 1, "engine": engine,
                                 "engine_internal_verification": engine == "candidate", **row})
        if snapshot(source) != expected:
            raise RuntimeError("Synthetic source changed during the trial.")
    print(json.dumps({"schema": 1, "windows_build": platform.version(), "profile": args.profile,
                      "seed": 13017, "bytes_per_copy": sum(sizes), "workers": args.workers,
                      "candidate_sha256": digest(candidate) if candidate else None,
                      "cache_control": "None; synthetic source was generated on the same volume",
                      "comparison": "Unequal engine verification; do not interpret as raw speed ranking",
                      "rows": rows}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
