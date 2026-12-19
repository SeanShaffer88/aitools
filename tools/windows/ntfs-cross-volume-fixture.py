#!/usr/bin/env python3
"""Prepare and measure a synthetic cross-volume NTFS move; never move/delete files."""
import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import sys
import uuid

BASE = "cross-volume-fixture-"
FILE = "sample.txt"
STREAM = ":aitools-fixture"
MARKER = "scope.json"
WRITE_NS = 1614834367000000000  # 2021-03-04T05:06:07Z
MAX_READ = 4096
REPARSE = 0x400
DEVICE = 0x40
HEX32 = re.compile(r"[0-9a-f]{32}")
HEX64 = re.compile(r"[0-9a-f]{64}")


class FileIdInfo(ctypes.Structure):
    _fields_ = [("volume", ctypes.c_uint64), ("file_id", ctypes.c_ubyte * 16)]


class Windows:
    def __init__(self):
        if sys.platform != "win32":
            raise OSError("This fixture requires Windows 11 x64 with two fixed NTFS volumes.")
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.drive_type = api.GetDriveTypeW
        self.drive_type.argtypes = [wintypes.LPCWSTR]
        self.drive_type.restype = wintypes.UINT
        self.volume_name = api.GetVolumeNameForVolumeMountPointW
        self.volume_name.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        self.volume_name.restype = wintypes.BOOL
        self.volume_info = api.GetVolumeInformationW
        self.volume_info.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
                                     ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
                                     ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
        self.volume_info.restype = wintypes.BOOL
        self.file_info = api.GetFileInformationByHandleEx
        self.file_info.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        self.file_info.restype = wintypes.BOOL
        self.create = api.CreateFileW
        self.create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        self.create.restype = wintypes.HANDLE
        self.close = api.CloseHandle
        self.close.argtypes = [wintypes.HANDLE]
        self.close.restype = wintypes.BOOL

    def fixed_ntfs(self, anchor):
        if (not re.fullmatch(r"[A-Za-z]:\\", anchor) or self.drive_type(anchor) != 3):
            raise ValueError("Both scratch roots must be on fixed local drives.")
        fs = ctypes.create_unicode_buffer(32)
        if not self.volume_info(anchor, None, 0, None, None, None, fs, len(fs)):
            raise ctypes.WinError(ctypes.get_last_error())
        if fs.value.upper() != "NTFS":
            raise ValueError("Both scratch roots must be on NTFS.")
        volume = ctypes.create_unicode_buffer(128)
        if not self.volume_name(anchor, volume, len(volume)):
            raise ctypes.WinError(ctypes.get_last_error())
        return volume.value.casefold()

    def read(self, path, fixture_id, optional=False):
        """Open the exact file/stream read-only, reject a reparse or hard-link rebinding."""
        import msvcrt
        handle = self.create(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
        if handle == ctypes.c_void_p(-1).value:
            error = ctypes.get_last_error()
            if optional and error in (2, 3):
                return None
            raise ctypes.WinError(error)
        try:
            fd = msvcrt.open_osfhandle(handle, os.O_BINARY | os.O_RDONLY)
        except OSError:
            self.close(handle)
            raise
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            valid_file(info)
            if info.st_size > MAX_READ:
                raise ValueError("Fixture file exceeds the inspection limit.")
            evidence = FileIdInfo()
            if not self.file_info(handle, 18, ctypes.byref(evidence), ctypes.sizeof(evidence)):
                raise ctypes.WinError(ctypes.get_last_error())
            data = stream.read(MAX_READ + 1)
            if len(data) > MAX_READ:
                raise ValueError("Fixture file exceeds the inspection limit.")
            token = sha256(bytes.fromhex(fixture_id) + bytes(evidence)).hexdigest()
            return data, info, token


def valid_file(info):
    attrs = info.st_file_attributes
    if (not stat.S_ISREG(info.st_mode) or attrs & (REPARSE | DEVICE)
            or info.st_nlink != 1):
        raise ValueError("A fixture must be a regular file, not a link, device, or reparse point.")


def safe_dir(path):
    # lstat from the drive root down; do not resolve and accidentally follow linked parents.
    path = Path(path)
    if not path.is_absolute() or path == Path(path.anchor) or any(part == ".." for part in path.parts):
        raise ValueError("Supply an existing absolute scratch directory below a drive root.")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        if part != part.rstrip(" .") or ":" in part:
            raise ValueError("Use exact Windows directory names without trailing dots or spaces.")
        current /= part
        info = current.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & (REPARSE | DEVICE):
            raise ValueError("Scratch directories cannot cross reparse points.")
    return current


def inspect(api, folder, fixture_id, optional=False):
    path = folder / FILE
    result = api.read(path, fixture_id, optional)
    if result is None:
        return {"present": False}
    data, attributes, token = result
    named = api.read(str(path) + STREAM, fixture_id, optional=True)
    if named is not None and named[2] != token:
        raise ValueError("The file identity changed during inspection.")
    current = api.read(path, fixture_id)
    if not consistent_file(current, result):
        raise ValueError("The file changed during inspection.")
    return {"present": True, "bytes": len(data), "sha256": sha256(data).hexdigest(),
            "named_stream_sha256": sha256(named[0]).hexdigest() if named else None,
            "last_write_utc": datetime.fromtimestamp(attributes.st_mtime, timezone.utc).isoformat(),
            "last_write_ns": attributes.st_mtime_ns, "file_identity": token}


def consistent_file(a, b):
    return a[0] == b[0] and a[1].st_mtime_ns == b[1].st_mtime_ns and a[2] == b[2]


def initial_payload(fixture_id):
    return f"synthetic default stream: {fixture_id}\n".encode("ascii")


def named_payload(fixture_id):
    return f"synthetic named stream: {fixture_id}\n".encode("ascii")


def check_marker(value, fixture_id):
    if (not isinstance(value, dict) or set(value) != {"fixture_id", "initial_identity"}
            or value["fixture_id"] != fixture_id or not isinstance(value["initial_identity"], str)
            or not HEX64.fullmatch(value["initial_identity"])):
        raise ValueError("Fixture scope marker does not match the supplied fixture ID.")
    return value


def compare(report, marker, fixture_id):
    if not report["present"]:
        return None
    return {"default_bytes_match": report["sha256"] == sha256(initial_payload(fixture_id)).hexdigest(),
            "named_stream_matches": report["named_stream_sha256"] == sha256(named_payload(fixture_id)).hexdigest(),
            "last_write_matches": report["last_write_ns"] == WRITE_NS,
            "original_file_identity_matches": report["file_identity"] == marker["initial_identity"]}


def run(args):
    api = Windows()
    raw_paths = [Path(args.source_root), Path(args.destination_root)]
    volumes = [api.fixed_ntfs(path.anchor) for path in raw_paths]
    if volumes[0] == volumes[1]:
        raise ValueError("The scratch roots must be on two different native volumes.")
    source, destination = map(safe_dir, raw_paths)
    fixture_id = uuid.uuid4().hex if args.command == "create" else args.fixture_id
    if not HEX32.fullmatch(fixture_id):
        raise ValueError("The fixture ID must have 32 lowercase hex characters.")
    source, destination = (source / (BASE + fixture_id), destination / (BASE + fixture_id))
    report = {"schema": 1, "fixture_id": fixture_id, "relative_file": f"{BASE}{fixture_id}/{FILE}"}
    if args.command == "create":
        if args.dry_run:
            return {**report, "dry_run": True, "writes": False}
        source.mkdir()
        destination.mkdir()
        original = source / FILE
        with original.open("xb") as output:
            output.write(initial_payload(fixture_id))
        with open(str(original) + STREAM, "xb") as output:
            output.write(named_payload(fixture_id))
        os.utime(original, ns=(WRITE_NS, WRITE_NS))
        first = inspect(api, source, fixture_id)
        marker = {"fixture_id": fixture_id, "initial_identity": first["file_identity"]}
        if not all(compare(first, marker, fixture_id).values()):
            raise OSError("Failed to establish the expected initial fixture.")
        for folder in (source, destination):
            with (folder / MARKER).open("x", encoding="ascii") as marker_file:
                json.dump(marker, marker_file)
        return {**report, "source": first, "destination": {"present": False}}
    source, destination = map(safe_dir, (source, destination))
    markers = [check_marker(json.loads(api.read(folder / MARKER, fixture_id)[0]), fixture_id)
               for folder in (source, destination)]
    if markers[0] != markers[1]:
        raise ValueError("The two fixture scope markers do not match.")
    for side, folder in (("source", source), ("destination", destination)):
        report[side] = inspect(api, folder, fixture_id, optional=True)
        report[side]["comparison"] = compare(report[side], markers[0], fixture_id)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "report"):
        command = sub.add_parser(name)
        command.add_argument("source_root", help="Existing scratch directory on the source volume")
        command.add_argument("destination_root", help="Existing scratch directory on a different volume")
        if name == "report":
            command.add_argument("fixture_id", help="ID printed by create")
        else:
            command.add_argument("--dry-run", action="store_true", help="Check caller-selected roots without writing")
    args = parser.parse_args(argv)
    try:
        receipt = run(args)
    except (OSError, ValueError) as exc:
        print(f"Fixture error: {getattr(exc, 'strerror', None) or str(exc)}", file=sys.stderr)
        return 1
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
