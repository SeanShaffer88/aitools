#!/usr/bin/env python3
"""Create, verify and time fixed synthetic ZIP workloads; never launch a target."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import stat
import statistics
import struct
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


# Reuse reviewed bounded ordinary-file reads, lexical path/ancestor checks
# and create-only writes rather than introducing another filesystem guard.
SAFE = module("_archive_integrity", HERE.parents[2] / "tools/testing/archive-integrity-fixture.py")
BENCH = module("_bench_runner", HERE.parent / "bench_runner.py")
Finding = SAFE.Finding
InputError = SAFE.InputError
MAX_ARCHIVE = 12 * 1024 * 1024
MAX_FILE = 4 * 1024 * 1024
MAX_ENTRIES = 160
PROFILES = {"tiny": (4, 4, 1024, 32768, 16384), "standard": (8, 16, 8192, 4194304, 2097152)}
EMPTY = "empty-dir"
TEXT = b"synthetic archive workload; original fixture data\n"


def need(ok, code):
    if not ok:
        raise Finding(code)


def data_for(name, count, family):
    """Deterministic bytes across platforms, no random device or input paths."""
    def repeat(n):
        return (TEXT * ((n + len(TEXT) - 1) // len(TEXT)))[:n]
    if family == "text":
        return repeat(count)
    if family == "entropy":
        return hashlib.shake_256(("archive-workload-v1:" + name).encode("utf-8")).digest(count)
    if family == "mixed":
        return repeat(count // 2) + hashlib.shake_256(("archive-workload-v1:" + name).encode("utf-8")).digest(count - count // 2)
    raise InputError("FAMILY")


def contract(profile):
    if profile not in PROFILES:
        raise InputError("PROFILE")
    groups, per_group, small, large, entropy = PROFILES[profile]
    specs = []
    for group in range(groups):
        for index in range(per_group):
            family = ("text", "entropy", "mixed")[index % 3]
            name = f"many/group-{group:02d}/item-{index:02d}.bin"
            specs.append((name, small, family))
    specs.extend([
        ("payload/large-text.txt", large, "text"),
        ("payload/high-entropy.bin", entropy, "entropy"),
        ("payload/mixed.bin", entropy // 2, "mixed"),
        ("unicode/naïve-日本語.txt", small, "text"),
        ("empty.txt", 0, "text"),
    ])
    files = [
        {"name": name, "bytes": n, "family": family,
         "sha256": SAFE.hash_bytes(data_for(name, n, family))}
        for name, n, family in sorted(specs)
    ]
    dirs = {EMPTY}
    for f in files:
        dirs.update(str(p) for p in PurePosixPath(f["name"]).parents if str(p) != ".")
    return {"schema": 1, "profile": profile, "files": files,
            "directories": sorted(dirs), "payload_bytes": sum(f["bytes"] for f in files)}


def create_dirs(root, directories):
    for name in sorted(directories, key=lambda n: (n.count("/"), n)):
        path = root / name
        SAFE.ancestors(path.parent)
        path.mkdir()


def create(root, profile):
    manifest = contract(profile)
    SAFE.ancestors(root.parent)
    # No existing root, link, replacement, deletion or overwrite is allowed.
    root.mkdir()
    source = root / "source"
    source.mkdir()
    create_dirs(source, manifest["directories"])
    for f in manifest["files"]:
        SAFE.write_new(source / f["name"], data_for(f["name"], f["bytes"], f["family"]))
    SAFE.write_new(root / "manifest.json", SAFE.json_bytes(manifest))
    return manifest


def read_contract(root, profile):
    SAFE.ancestors(root)
    expected = contract(profile)
    need(SAFE.regular_bytes(root / "manifest.json", 128 * 1024) == SAFE.json_bytes(expected),
         "MANIFEST_MISMATCH")
    return expected


def verify_tree(root, expected, directory_policy):
    """Read only expected trees; never walk an unrecognized name or link."""
    dirs = set(expected["directories"])
    files = {f["name"]: f for f in expected["files"]}
    SAFE.ancestors(root)
    present_empty = EMPTY in SAFE.names(root)
    if directory_policy == "files-only" and not present_empty:
        dirs.remove(EMPTY)
    for parent in ["", *sorted(dirs)]:
        local = root / parent
        wanted = {PurePosixPath(name).name for name in dirs | set(files)
                  if str(PurePosixPath(name).parent) == (parent or ".")}
        need(SAFE.names(local) == wanted, "TREE_ENTRIES_MISMATCH")
    for name, f in files.items():
        data = SAFE.regular_bytes(root / name, f["bytes"])
        need(len(data) == f["bytes"] and SAFE.hash_bytes(data) == f["sha256"],
             "TREE_PAYLOAD_MISMATCH")
    return {"files_verified": len(files), "empty_directory_present": present_empty}


def verify_source(root, expected):
    return verify_tree(root / "source", expected, "strict")


def safe_members(z, expected, directory_policy, name_layout="relative"):
    """Admit only exact fixed names before any member read; reject suspicious metadata."""
    prefix = "source/" if name_layout == "source-folder" else ""
    files = {prefix + f["name"]: f for f in expected["files"]}
    dirs = {prefix + d + "/" for d in expected["directories"]}
    if prefix:
        dirs.add(prefix)
    entries = z.infolist()
    need(0 < len(entries) <= MAX_ENTRIES, "ZIP_MEMBER_COUNT")
    seen = set()
    file_names = set()
    dir_names = set()
    for item in entries:
        n = item.filename
        need(item.orig_filename == n and n in files.keys() | dirs, "ZIP_UNEXPECTED_NAME")
        need(n.casefold() not in seen, "ZIP_DUPLICATE_NAME")
        seen.add(n.casefold())
        kind = stat.S_IFMT(item.external_attr >> 16)
        need(not item.flag_bits & 1 and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
             and 0 <= item.compress_size <= MAX_ARCHIVE, "ZIP_UNSUPPORTED_MEMBER")
        if n in dirs:
            need(item.is_dir() and item.file_size == 0 and kind in (0, stat.S_IFDIR),
                 "ZIP_DIRECTORY_METADATA")
            dir_names.add(n)
        else:
            need(not item.is_dir() and item.file_size == files[n]["bytes"]
                 and kind in (0, stat.S_IFREG), "ZIP_FILE_METADATA")
            file_names.add(n)
    need(file_names == set(files), "ZIP_MISSING_FILE")
    present_empty = prefix + EMPTY + "/" in dir_names
    need(directory_policy == "files-only" or present_empty, "ZIP_MISSING_EMPTY_DIRECTORY")
    return files, entries, present_empty


def check_member(z, item, expected):
    limit = expected["bytes"] if expected is not None else 0
    # Python zipfile checks the member CRC while reading to EOF. Count and
    # independent SHA-256 are additional checks; never call extractall.
    with z.open(item) as stream:
        payload = stream.read(limit + 1)
        need(len(payload) == limit and stream.read(1) == b"", "ZIP_MEMBER_LENGTH")
    if expected is not None:
        need(SAFE.hash_bytes(payload) == expected["sha256"], "ZIP_MEMBER_HASH")
    return payload


def preflight_zip(raw):
    # Bound the central-directory entry count before zipfile allocates its
    # member table. The fixed workload needs neither ZIP64 nor multipart,
    # comment-bearing or self-extracting archives.
    need(22 <= len(raw) <= MAX_ARCHIVE and raw.startswith(b"PK\x03\x04"),
         "ZIP_SIZE_OR_HEADER")
    end = len(raw) - 22
    signature, disk, start_disk, count, total, size, offset, comment = struct.unpack_from(
        "<4s4H2LH", raw, end
    )
    need(signature == b"PK\x05\x06" and disk == start_disk == comment == 0
         and count == total and 0 < total <= MAX_ENTRIES
         and 0 < size <= MAX_ARCHIVE and offset > 0 and offset + size == end,
         "ZIP_CENTRAL_DIRECTORY_LIMIT")
    # EOCD count is not trusted by itself: walk exactly that many bounded
    # central records and require complete coverage of the declared table.
    cursor = offset
    for _ in range(total):
        need(cursor + 46 <= end and raw[cursor:cursor + 4] == b"PK\x01\x02",
             "ZIP_CENTRAL_DIRECTORY_LIMIT")
        name_len, extra_len, comment_len, disk_start = struct.unpack_from("<4H", raw, cursor + 28)
        local_offset = struct.unpack_from("<L", raw, cursor + 42)[0]
        need(0 < name_len <= 512 and extra_len <= 4096 and comment_len <= 4096
             and disk_start == 0 and local_offset < offset,
             "ZIP_CENTRAL_DIRECTORY_LIMIT")
        cursor += 46 + name_len + extra_len + comment_len
        need(cursor <= end, "ZIP_CENTRAL_DIRECTORY_LIMIT")
    need(cursor == end, "ZIP_CENTRAL_DIRECTORY_LIMIT")


def verify_zip_bytes(raw, expected, directory_policy, name_layout="relative"):
    preflight_zip(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files, entries, present_empty = safe_members(z, expected, directory_policy, name_layout)
        methods = {"store": 0, "deflate": 0}
        for item in entries:
            check_member(z, item, files.get(item.filename))
            if not item.is_dir():
                methods["store" if item.compress_type == zipfile.ZIP_STORED else "deflate"] += 1
    return {"files_verified": len(files), "empty_directory_present": present_empty,
            "archive_bytes": len(raw), "archive_sha256": SAFE.hash_bytes(raw), "methods": methods}


def verify_zip(path, expected, directory_policy, name_layout="relative"):
    return verify_zip_bytes(SAFE.regular_bytes(path, MAX_ARCHIVE), expected, directory_policy, name_layout)


def reference_zip(source, output, expected):
    # Fixed timestamps, names and level. This reads synthetic source files
    # and writes a real ZIP; counts are not performance assertions.
    SAFE.ancestors(output.parent)
    with output.open("xb") as raw, zipfile.ZipFile(raw, "w") as z:
        for directory in expected["directories"]:
            item = zipfile.ZipInfo(directory + "/", (2026, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
            z.writestr(item, b"")
        for f in expected["files"]:
            data = SAFE.regular_bytes(source / f["name"], f["bytes"])
            need(len(data) == f["bytes"] and SAFE.hash_bytes(data) == f["sha256"],
                 "SOURCE_CHANGED")
            item = zipfile.ZipInfo(f["name"], (2026, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = (stat.S_IFREG | 0o644) << 16
            z.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)


def reference_extract(archive, output, expected):
    # Only our reviewed fixed roster; never extract archive-supplied paths.
    raw = SAFE.regular_bytes(archive, MAX_ARCHIVE)
    preflight_zip(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        files, entries, _ = safe_members(z, expected, "strict")
        SAFE.ancestors(output.parent)
        output.mkdir()
        create_dirs(output, expected["directories"])
        for item in entries:
            data = check_member(z, item, files.get(item.filename))
            if not item.is_dir():
                SAFE.write_new(output / files[item.filename]["name"], data)


def timed(fn, *args):
    start, cpu = time.perf_counter(), time.process_time()
    result = fn(*args)
    return result, {"wall_ms": round((time.perf_counter() - start) * 1000, 3),
                    "cpu_ms": round((time.process_time() - cpu) * 1000, 3)}


def summary(trials, field):
    timings = [t[field]["wall_ms"] for t in trials]
    return {"min_ms": min(timings), "median_ms": round(statistics.median(timings), 3),
            "p95_ms": BENCH.percentile(timings, 95), "max_ms": max(timings)}


def reference(root, profile, trials):
    expected = create(root, profile)
    verify_source(root, expected)
    results = []
    for number in range(1, trials + 1):
        folder = root / f"trial-{number:02d}"
        folder.mkdir()
        archive, output = folder / "result.zip", folder / "extracted"
        _, packed = timed(reference_zip, root / "source", archive, expected)
        _, extracted = timed(reference_extract, archive, output, expected)

        def verify():
            z = verify_zip(archive, expected, "strict")
            tree = verify_tree(output, expected, "strict")
            verify_source(root, expected)
            return {"zip": z, "tree": tree}

        proof, verified = timed(verify)
        results.append({"trial": number, "compression": packed, "extraction": extracted,
                        "verification": verified, "proof": proof})
    return {"operation": "reference", "classification": "python-stdlib-reference-only",
            "profile": profile, "payload_bytes": expected["payload_bytes"],
            "runs": results, "summary": {name: summary(results, name)
                                        for name in ("compression", "extraction", "verification")},
            "cache": "uncontrolled; not cold-cache evidence", "peak_memory": "not measured"}


def main(argv=None):
    parser = SAFE.Parser(description=__doc__)
    parser.add_argument("operation", choices=("create", "check-zip", "check-tree", "reference"))
    parser.add_argument("--root", required=True)
    parser.add_argument("--profile", choices=PROFILES, default="tiny")
    parser.add_argument("--directory-policy", choices=("strict", "files-only"), default="strict")
    parser.add_argument("--name-layout", choices=("relative", "source-folder"), default="relative")
    parser.add_argument("--trials", type=int)
    try:
        a = parser.parse_args(argv)
        root = SAFE.absolute_root(a.root)
        if a.operation in ("create", "reference") and (a.directory_policy != "strict" or a.name_layout != "relative"):
            raise InputError("CHECK_ONLY_OPTION")
        if a.trials is not None and (a.operation != "reference" or not 1 <= a.trials <= 5):
            raise InputError("TRIAL_LIMIT")
        if sys.version_info < (3, 12):
            raise InputError("PYTHON_3_12_REQUIRED")
        if a.operation == "create":
            expected = create(root, a.profile)
            result = {"operation": "create", "profile": a.profile,
                      "files": len(expected["files"]), "payload_bytes": expected["payload_bytes"]}
        elif a.operation == "reference":
            result = reference(root, a.profile, a.trials or 3)
        else:
            expected = read_contract(root, a.profile)
            verify_source(root, expected)
            if a.operation == "check-zip":
                proof = verify_zip(root / "result.zip", expected, a.directory_policy, a.name_layout)
            else:
                output = root / "extracted"
                if a.name_layout == "source-folder":
                    need(SAFE.names(output) == {"source"}, "TREE_ENTRIES_MISMATCH")
                    output = output / "source"
                proof = verify_tree(output, expected, a.directory_policy)
            result = {"operation": a.operation, "profile": a.profile,
                      "directory_policy": a.directory_policy, "name_layout": a.name_layout,
                      "proof": proof}
        print(json.dumps({"schema": 1, "ok": True, **result}, sort_keys=True))
        return 0
    except InputError as exc:
        print(json.dumps({"schema": 1, "ok": False, "finding": str(exc)}))
        return 2
    except Finding as exc:
        print(json.dumps({"schema": 1, "ok": False, "finding": exc.code}))
        return 1
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        # No raw exception strings or paths. Preserve incomplete scratch files.
        print(json.dumps({"schema": 1, "ok": False, "finding": "IO_OR_FORMAT_ERROR"}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
