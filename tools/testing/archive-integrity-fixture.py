#!/usr/bin/env python3
"""Create and check tiny, fixed synthetic transactional ZIP/CBZ folder fixtures.

Use --help for the two explicit local operations. No target is executed.
"""
import argparse
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import zlib

SCHEMA = 1
MAX_ARCHIVE = 4096
MAX_FILE = 4096
MAX_JSON = 16384
MAX_CHILDREN = 16
SENTINEL = b"existing output remains untouched\n"
PROFILES = ("zip", "cbz")
CASES = {
    "valid-store": (0, "none"),
    "valid-deflate": (8, "none"),
    "crc-store": (0, "crc"),
    "crc-deflate": (8, "crc"),
    "short-store": (0, "short"),
    "long-store": (0, "long"),
}
SAFE_RESULT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")


class InputError(Exception):
    """Only stable, non-sensitive input codes are returned."""


class Finding(Exception):
    """A bounded fixture/tree mismatch, never an arbitrary pathname."""

    def __init__(self, code):
        self.code = code


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError("ARGUMENTS")


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode("ascii")


def deflate_block(data):
    # Fixed one-block raw Deflate (stored block). No variable compression
    # ratio or dependency on platform zlib output.
    size = len(data)
    assert 0 < size < 256
    return b"\x01" + struct.pack("<HH", size, size ^ 0xFFFF) + data


def png(pixel):
    # Original tiny RGBA image for a real image-shaped CBZ input.
    raw = b"\x00" + pixel

    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", binascii.crc32(kind + payload)))

    image = b"\x78\x01" + deflate_block(raw) + struct.pack(">I", zlib.adler32(raw))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", image) + chunk(b"IEND", b""))


def members(profile):
    if profile == "zip":
        return (("first.txt", b"first synthetic member\n"),
                ("last.bin", b"last synthetic member\n"))
    if profile == "cbz":
        return (("001.png", png(b"\x80\x10\x20\xff")),
                ("002.png", png(b"\x20\x10\x80\xff")))
    raise InputError("PROFILE")


def case_definitions(profile):
    members(profile)  # validates the fixed profile before any filesystem access
    return {**CASES, **({"directory-data": (0, "directory")} if profile == "zip" else {})}


def fixture_bytes(profile, case):
    method, variant = case_definitions(profile)[case]
    local = bytearray()
    central = bytearray()
    entries = members(profile)
    if variant == "directory":
        entries = (entries[0], ("nonempty/", b"directory payload\n"))
    # Fixed standard local and central headers, no user-defined archive inputs.
    for index, (name, data) in enumerate(entries):
        name = name.encode("ascii")
        stored = data if method == 0 else deflate_block(data)
        crc = binascii.crc32(data)
        declared = len(data)
        if index == 1:
            if variant == "crc":
                crc ^= 1
            elif variant == "short":
                declared -= 2
            elif variant == "long":
                declared += 2
        offset = len(local)
        local += struct.pack("<I5H3I2H", 0x04034B50, 20, 0, method, 0, 33,
                             crc, len(stored), declared, len(name), 0)
        local += name + stored
        central += struct.pack("<I6H3I5H2I", 0x02014B50, 20, 20, 0, method, 0, 33,
                               crc, len(stored), declared, len(name), 0, 0, 0, 0,
                               0x10 if name.endswith(b"/") else 0, offset)
        central += name
    result = bytes(local + central + struct.pack("<I4H2IH", 0x06054B50, 0, 0, 2, 2,
                                                len(central), len(local), 0))
    assert len(result) < MAX_ARCHIVE
    return result


def manifest(profile):
    expected_files = [{"name": name, "size": len(data), "sha256": hash_bytes(data)}
                      for name, data in members(profile)]
    rows = []
    for case, (_, variant) in sorted(case_definitions(profile).items()):
        data = fixture_bytes(profile, case)
        passed = variant == "none"
        rows.append({
            "id": case, "archive": f"{case}/input.{profile}", "output": f"{case}/out",
            "archive_size": len(data), "archive_sha256": hash_bytes(data),
            "expected_status": "done" if passed else "failed",
            "expected_members": expected_files if passed else [],
        })
    return {"schema": SCHEMA, "profile": profile, "cases": rows,
            "sentinel": {"path": "occupied/keep.txt", "sha256": hash_bytes(SENTINEL)}}


def linked(info):
    return (stat.S_ISLNK(info.st_mode)
            or bool(getattr(info, "st_file_attributes", 0)
                    & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def ordinary_dir(path):
    info = path.lstat()
    if linked(info) or not stat.S_ISDIR(info.st_mode):
        raise Finding("UNSAFE_DIRECTORY")


def absolute_root(value):
    path = Path(value)
    if (not path.is_absolute() or ".." in path.parts or not 2 <= len(path.parts) <= 32
            or "\x00" in value or len(value) > 1024
            or any(":" in segment or "\\" in segment for segment in path.parts[1:])):
        raise InputError("ABSOLUTE_LOCAL_ROOT_REQUIRED")
    # UNC and device paths are never accepted as explicit roots.
    if path.anchor.startswith(("\\\\", "//")):
        raise InputError("ABSOLUTE_LOCAL_ROOT_REQUIRED")
    return path


def ancestors(path):
    # Do not resolve through a symlink or junction, even for the selected root.
    current = Path(path.anchor)
    ordinary_dir(current)
    for segment in path.parts[1:]:
        current = current / segment
        ordinary_dir(current)


def names(path):
    ancestors(path)
    entries = set()
    with os.scandir(path) as directory:
        for entry in directory:
            if len(entries) == MAX_CHILDREN:
                raise Finding("TOO_MANY_CHILDREN")
            entries.add(entry.name)
    return entries


def regular_snapshot(info, windows):
    if linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise Finding("UNSAFE_FILE")
    if windows:
        birth = getattr(info, "st_birthtime_ns", None)
        attributes = getattr(info, "st_file_attributes", None)
        if (type(getattr(info, "st_dev", None)) is not int or not info.st_dev
                or type(getattr(info, "st_ino", None)) is not int or not info.st_ino
                or type(birth) is not int or type(attributes) is not int):
            raise Finding("FILE_IDENTITY_UNAVAILABLE")
        # CPython 3.12 path stat substitutes birthtime for ctime; handle
        # fstat returns ChangeTime. Path stat can also infer execute bits
        # from the extension. Compare only genuinely comparable fields
        # across APIs; retain full mode and ctime within each API below.
        common = (info.st_dev, info.st_ino, info.st_mode & ~0o111,
                  info.st_size, info.st_nlink, info.st_mtime_ns, birth, attributes)
    else:
        common = (info.st_dev, info.st_ino, info.st_mode, info.st_size,
                  info.st_nlink, info.st_mtime_ns, info.st_ctime_ns)
    return common, (common, info.st_mode, info.st_ctime_ns)


def regular_bytes(path, limit):
    ancestors(path.parent)
    windows = os.name == "nt"
    before = path.lstat()
    before_id, before_snapshot = regular_snapshot(before, windows)
    if before.st_size > limit:
        raise Finding("OVERSIZE_FILE")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0)
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    try:
        opened_id, opened_snapshot = regular_snapshot(os.fstat(fd), windows)
        if opened_id != before_id:
            raise Finding("FILE_CHANGED")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        after_id, after_snapshot = regular_snapshot(os.fstat(fd), windows)
        ancestors(path.parent)
        final_id, final_snapshot = regular_snapshot(path.lstat(), windows)
        if (len(data) != before.st_size or len(data) > limit
                or after_id != before_id or after_snapshot != opened_snapshot
                or final_id != before_id or final_snapshot != before_snapshot):
            raise Finding("FILE_CHANGED")
        return data
    finally:
        os.close(fd)


def write_new(path, data):
    ancestors(path.parent)
    with path.open("xb") as stream:
        stream.write(data)


def create(root, profile):
    contract = manifest(profile)
    # The parent already exists and every ancestor is ordinary. Never reuse,
    # delete, or overwrite an existing root, even after a failed generation.
    ancestors(root.parent)
    root.mkdir()
    for row in contract["cases"]:
        case = root / row["id"]
        case.mkdir()
        out = case / "out"
        out.mkdir()
        occupied = out / "occupied"
        occupied.mkdir()
        write_new(occupied / "keep.txt", SENTINEL)
        write_new(case / f"input.{profile}", fixture_bytes(profile, row["id"]))
    write_new(root / "manifest.json", json_bytes(contract))
    return contract


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("RECEIPT_DUPLICATE_KEY")
        result[key] = value
    return result


def receipt(root, contract):
    try:
        value = json.loads(regular_bytes(root / "receipt.json", MAX_JSON).decode("utf-8"),
                           object_pairs_hook=strict_pairs)
    except (UnicodeError, ValueError, RecursionError):
        raise InputError("RECEIPT_JSON") from None
    if (not isinstance(value, dict) or set(value) != {"schema", "cases"}
            or type(value["schema"]) is not int or value["schema"] != SCHEMA
            or not isinstance(value["cases"], list)
            or len(value["cases"]) != len(contract["cases"])):
        raise InputError("RECEIPT_SHAPE")
    allowed = {row["id"] for row in contract["cases"]}
    actual = {}
    for row in value["cases"]:
        if (not isinstance(row, dict) or set(row) != {"id", "status"}
                or not isinstance(row["id"], str) or row["id"] not in allowed
                or row["id"] in actual or not isinstance(row["status"], str)
                or row["status"] not in ("done", "failed", "canceled")):
            raise InputError("RECEIPT_CASE")
        actual[row["id"]] = row["status"]
    return actual


def inspect_case(root, profile, row):
    case = root / row["id"]
    if names(case) != {f"input.{profile}", "out"}:
        raise Finding("CASE_LAYOUT")
    if regular_bytes(case / f"input.{profile}", MAX_ARCHIVE) != fixture_bytes(profile, row["id"]):
        raise Finding("SOURCE_CHANGED")
    out = case / "out"
    entries = names(out)
    if "occupied" not in entries:
        raise Finding("SENTINEL_MISSING")
    occupied = out / "occupied"
    if names(occupied) != {"keep.txt"} or regular_bytes(occupied / "keep.txt", MAX_FILE) != SENTINEL:
        raise Finding("SENTINEL_CHANGED")
    entries.remove("occupied")
    if row["expected_status"] == "failed":
        if entries:
            raise Finding("FAILED_CASE_RESIDUAL")
        return "unchanged"
    if len(entries) != 1:
        raise Finding("SUCCESS_RESULT_COUNT")
    result_name = next(iter(entries))
    if (not SAFE_RESULT.fullmatch(result_name) or result_name.endswith(".")
            or result_name.casefold() == "occupied"):
        raise Finding("RESULT_NAME")
    result = out / result_name
    expected = dict(members(profile))
    if names(result) != set(expected):
        raise Finding("RESULT_LAYOUT")
    for name, data in sorted(expected.items()):
        if regular_bytes(result / name, MAX_FILE) != data:
            raise Finding("RESULT_CONTENT")
    return "verified"


def finding(code, case=None):
    return {"code": code, "case": case}


def check(root, profile):
    contract = manifest(profile)
    expected_root = {"manifest.json", "receipt.json"} | {row["id"] for row in contract["cases"]}
    # The manifest is itself a fixed expected byte sequence, not authority
    # for reading a caller-controlled archive/output path.
    if names(root) != expected_root:
        raise Finding("ROOT_LAYOUT")
    if regular_bytes(root / "manifest.json", MAX_JSON) != json_bytes(contract):
        raise Finding("MANIFEST_CHANGED")
    reported = receipt(root, contract)
    results, findings = [], []
    for row in contract["cases"]:
        case = row["id"]
        status_ok = reported[case] == row["expected_status"]
        if not status_ok:
            findings.append(finding("REPORTED_STATUS", case))
        observed = "mismatch"
        try:
            observed = inspect_case(root, profile, row)
        except Finding as exc:
            findings.append(finding(exc.code, case))
        except FileNotFoundError:
            findings.append(finding("MISSING_ENTRY", case))
        results.append({"id": case, "expected_status": row["expected_status"],
                        "reported_status": reported[case], "reported_status_matches": status_ok,
                        "filesystem": observed})
    return results, findings


def result(operation, profile, cases, findings, ok):
    return {"schema": SCHEMA, "operation": operation, "profile": profile,
            "ok": ok, "counts": {"cases": len(cases), "findings": len(findings)},
            "cases": cases, "findings": findings}


def main(argv=None):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    for operation in ("create", "check"):
        p = sub.add_parser(operation)
        p.add_argument("--root", required=True, help="Explicit absolute disposable fixture root")
        p.add_argument("--profile", required=True, choices=PROFILES)
        p.add_argument("--json", action="store_true", help="JSON stdout (always emitted)")
    args = None
    try:
        args = parser.parse_args(argv)
        root = absolute_root(args.root)
        if args.operation == "create":
            contract = create(root, args.profile)
            cases = [{"id": row["id"], "archive_sha256": row["archive_sha256"],
                      "expected_status": row["expected_status"]}
                     for row in contract["cases"]]
            outcome, exit_code = result(args.operation, args.profile, cases, [], True), 0
        else:
            cases, findings = check(root, args.profile)
            outcome = result(args.operation, args.profile, cases, findings, not findings)
            exit_code = int(bool(findings))
    except Finding as exc:
        # Structural mismatches are policy findings for check, unsafe input for create.
        op = args.operation if args else None
        outcome = result(op, args.profile if args else None, [], [finding(exc.code)], False)
        exit_code = 1 if op == "check" else 2
    except InputError as exc:
        outcome = result(args.operation if args else None, args.profile if args else None,
                         [], [finding(str(exc))], False)
        exit_code = 2
    except (OSError, KeyboardInterrupt):
        outcome = result(args.operation if args else None, args.profile if args else None,
                         [], [finding("IO_ERROR")], False)
        exit_code = 2
    print(json_bytes(outcome).decode("ascii"), end="")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
