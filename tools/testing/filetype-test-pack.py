#!/usr/bin/env python3
"""Create and verify a bounded synthetic FileTypeTestPack. Use --help; never execute samples."""
from __future__ import annotations

import argparse
import csv
from contextlib import contextmanager, ExitStack
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import threading
import wave
import zipfile

VERSION = "0.1.0"
SCHEMA = 1
MAX_FILE = 64 * 1024
MAX_TOTAL = 512 * 1024
MAX_MANIFEST = 64 * 1024
MAX_OUTPUT = 64 * 1024
TIMEOUT = 15
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
ROOT = Path(__file__).resolve().parents[2]
FORMATS = {"png": ("PNG", "image/png"), "pdf": ("PDF", "application/pdf"),
           "text": ("plain text", "text/plain"), "csv": ("CSV", "text/csv"),
           "json": ("JSON", "application/json"), "zip": ("ZIP", "application/zip"),
           "wav": ("WAV PCM", "audio/wav")}


def load_module(filename, module_name):
    p = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(module_name, p)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ARCHIVE = load_module("archive-integrity-fixture.py", "archive_fixture")
STRUCTURED = load_module("filetype-structured-recipes.py", "structured_recipes")
FORMATS.update(STRUCTURED.FORMATS)
PROFILES = ("core", "negative", "structured", "all")


class Refused(Exception):
    pass


class Mismatch(Exception):
    pass


class Cancelled(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refused("ARGUMENTS")


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def read_json(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=strict_pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))


def pdf_bytes():
    content = b"1 0 0 rg\n20 20 80 40 re f\n0 0 0 rg\nBT /F1 12 Tf 20 80 Td (FTT PDF) Tj ET\n"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
               b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"endstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n"
    for offset in offsets[1:]:
        data += f"{offset:010d} 00000 n \n".encode()
    data += f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(data)


def wav_bytes(tone):
    # Non-musical fixed 1 kHz test signal, 0.1 s, or silence. No recording.
    period = (0, 7071, 10000, 7071, 0, -7071, -10000, -7071) if tone else (0,) * 8
    pcm = struct.pack("<800h", *(period * 100))
    fmt = struct.pack("<HHIIHH", 1, 1, 8000, 16000, 2, 16)
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<I", len(fmt))
            + fmt + b"data" + struct.pack("<I", len(pcm)) + pcm)


def damaged_png():
    data = bytearray(ARCHIVE.png(b"\xff\x00\x00\xff"))
    index = data.index(b"IDAT")
    length = int.from_bytes(data[index-4:index], "big")
    data[index+4+length] ^= 1  # CRC only; no unsafe dimensions or oversized payload
    return bytes(data)


def row(id_, suffix, family, expected, build, negative=False):
    return {"id": id_, "filename": id_ + "." + suffix, "extension": "." + suffix,
            "family": family, "format": FORMATS[family][0], "mime": FORMATS[family][1],
            "expected_signature": expected.get("signature", family if family in ("png", "pdf", "zip", "wav") else "text"), "profile": "negative" if negative else "core",
            "validity": "intentional-invalid" if negative else "valid-structural-only",
            "expected": expected, "build": build}


CATALOG = {r["id"]: r for r in (
    row("png-red", "png", "png", {"decode": "pass", "size": [1, 1], "rgba": [255, 0, 0, 255]}, lambda: ARCHIVE.png(b"\xff\x00\x00\xff")),
    row("png-alpha", "png", "png", {"decode": "pass", "size": [1, 1], "rgba": [0, 255, 255, 64]}, lambda: ARCHIVE.png(b"\x00\xff\xff\x40")),
    row("png-bad-crc", "png", "png", {"decode": "reject", "signature": "png"}, damaged_png, True),
    row("png-text-mismatch", "png", "png", {"decode": "reject", "signature": "text"}, lambda: b"FTT not a PNG\n", True),
    row("pdf-vector", "pdf", "pdf", {"decode": "pass", "pages": 1, "points": [200, 100], "pixel_red": [50, 60], "pixel_white": [5, 5]}, pdf_bytes),
    row("pdf-incomplete", "pdf", "pdf", {"decode": "reject", "signature": "pdf"}, lambda: b"%PDF-1.4\nFTT intentionally incomplete\n", True),
    row("text-ascii", "txt", "text", {"decode": "pass", "encoding": "ascii", "lines": ["FTT synthetic", "ALPHA=3"]}, lambda: b"FTT synthetic\nALPHA=3\n"),
    row("text-utf8-bom", "txt", "text", {"decode": "pass", "encoding": "utf-8-sig", "lines": ["FTT café", "\u03a9"]}, lambda: b"\xef\xbb\xbfFTT caf\xc3\xa9\r\n\xce\xa9\r\n"),
    row("text-empty", "txt", "text", {"decode": "pass", "encoding": "utf-8", "lines": []}, lambda: b""),
    row("csv-quoted", "csv", "csv", {"decode": "pass", "rows": [["name", "value"], ["ALPHA, BETA", "003"], ["line\nbreak", "5"]]}, lambda: b'name,value\r\n"ALPHA, BETA",003\r\n"line\nbreak",5\r\n'),
    row("csv-broken-quote", "csv", "csv", {"decode": "reject"}, lambda: b'name,value\n"ALPHA,3\n', True),
    row("json-typed", "json", "json", {"decode": "pass", "value": {"item": "ALPHA", "quantity": 3, "enabled": True, "note": None, "array": [1, "2"]}}, lambda: b'{"item":"ALPHA","quantity":3,"enabled":true,"note":null,"array":[1,"2"]}\n'),
    row("json-truncated", "json", "json", {"decode": "reject"}, lambda: b'{"item":"ALPHA",\n', True),
    row("zip-stored", "zip", "zip", {"decode": "pass", "method": 0, "members": {"first.txt": "first synthetic member\n", "last.bin": "last synthetic member\n"}}, lambda: ARCHIVE.fixture_bytes("zip", "valid-store")),
    row("zip-deflate", "zip", "zip", {"decode": "pass", "method": 8, "members": {"first.txt": "first synthetic member\n", "last.bin": "last synthetic member\n"}}, lambda: ARCHIVE.fixture_bytes("zip", "valid-deflate")),
    row("zip-bad-crc", "zip", "zip", {"decode": "reject", "signature": "zip"}, lambda: ARCHIVE.fixture_bytes("zip", "crc-store"), True),
    row("wav-tone", "wav", "wav", {"decode": "pass", "channels": 1, "rate": 8000, "frames": 800, "sample_width": 2, "peak": 10000, "period": [0, 7071, 10000, 7071, 0, -7071, -10000, -7071]}, lambda: wav_bytes(True)),
    row("wav-silence", "wav", "wav", {"decode": "pass", "channels": 1, "rate": 8000, "frames": 800, "sample_width": 2, "peak": 0, "period": [0]*8}, lambda: wav_bytes(False)),
)}
CATALOG.update({r["id"]: r for r in STRUCTURED.recipes(row)})


def describe(case):
    return {k: v for k, v in case.items() if k != "build"}


def selected(profile, ids):
    if profile not in PROFILES:
        raise Refused("PROFILE")
    allowed = [key for key, value in sorted(CATALOG.items()) if profile == "all" or value["profile"] == profile]
    if not ids:
        return allowed
    raw = ids.split(",")
    if len(raw) > len(CATALOG) or len(set(raw)) != len(raw) or any(x not in allowed for x in raw):
        raise Refused("FIXTURE_SELECTION")
    return sorted(raw)


def manifest_for(ids):
    rows = []
    for key in ids:
        case = CATALOG[key]
        data = case["build"]()
        if len(data) > MAX_FILE:
            raise Refused("RECIPE_LIMIT")
        rows.append({**describe(case), "path": case["profile"] + "/" + case["filename"],
                     "bytes": len(data), "sha256": sha(data), "content_origin": "original synthetic",
                     "license": "MIT" if case["family"] == "zip" else "CC0-1.0", "execution": "never", "recipe_revision": 1})
    total = sum(row["bytes"] for row in rows)
    if total > MAX_TOTAL or not rows:
        raise Refused("RECIPE_LIMIT")
    return {"schema": SCHEMA, "version": VERSION, "total_bytes": total, "fixtures": rows}


def safe_name(name):
    if (not isinstance(name, str) or not NAME.fullmatch(name)
            or name.casefold() in {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}):
        raise Refused("PACK_NAME")
    return name


@contextmanager
def windows_hold(path, directory):
    # On Windows pin each ordinary ancestor against rename/delete, and input
    # files against write/delete. Attribute/identity checks reject reparses.
    # POSIX uses the existing no-follow read, exclusive creation and before/
    # after directory identities; no adversarial parent-race guarantee.
    if os.name != "nt":
        yield
        return
    import ctypes
    from ctypes import wintypes
    class Info(ctypes.Structure):
        _fields_ = [("attributes", wintypes.DWORD), ("creation", wintypes.FILETIME),
                    ("access", wintypes.FILETIME), ("write", wintypes.FILETIME),
                    ("volume", wintypes.DWORD), ("size_high", wintypes.DWORD),
                    ("size_low", wintypes.DWORD), ("links", wintypes.DWORD),
                    ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD)]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = (ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p)
    create.restype = ctypes.c_void_p
    get = kernel.GetFileInformationByHandle
    get.argtypes = (ctypes.c_void_p, ctypes.POINTER(Info)); get.restype = wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes = (ctypes.c_void_p,); close.restype = wintypes.BOOL
    before = path.lstat()
    if ARCHIVE.linked(before) or (not stat.S_ISDIR(before.st_mode) if directory else not stat.S_ISREG(before.st_mode) or before.st_nlink != 1):
        raise Refused("UNSAFE_HELD_PATH")
    handle = create(str(path), 0x80 if directory else 0x80000000, 3 if directory else 1,
                    None, 3, 0x02200000 if directory else 0x00200000, None)
    if handle is None or handle == ctypes.c_void_p(-1).value:
        raise Refused("PATH_HOLD_UNAVAILABLE")
    try:
        info = Info()
        after = path.lstat()
        if (not get(handle, ctypes.byref(info)) or info.attributes & 0x400
                or bool(info.attributes & 0x10) != directory
                or (not directory and info.links != 1)
                or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
                or (int(info.index_high) << 32 | int(info.index_low)) != after.st_ino):
            raise Refused("HELD_PATH_CHANGED")
        yield
    finally:
        close(handle)


@contextmanager
def hold_dirs(path):
    ARCHIVE.ancestors(path)
    with ExitStack() as stack:
        current = Path(path.anchor)
        stack.enter_context(windows_hold(current, True))
        for part in path.parts[1:]:
            current = current / part
            stack.enter_context(windows_hold(current, True))
        yield


def directory_identity(path):
    ARCHIVE.ancestors(path)
    st = path.lstat()
    if not st.st_ino or not stat.S_ISDIR(st.st_mode):
        raise Refused("DIRECTORY_IDENTITY")
    return st.st_dev, st.st_ino


def local_fixed_drive(path):
    if os.name == "nt":
        import ctypes
        fn = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
        fn.argtypes = [ctypes.c_wchar_p]
        fn.restype = ctypes.c_uint
        if fn(path.anchor) != 3:
            raise Refused("LOCAL_FIXED_DRIVE_REQUIRED")


def local_scratch(value):
    # Reject dot components before pathlib normalizes them; reject drive root,
    # aliases, user home, source trees, and nonlocal/reparse paths.
    if not isinstance(value, str) or any(p in (".", "..") for p in re.split(r"[/\\]", value)):
        raise Refused("SCRATCH_PATH")
    path = ARCHIVE.absolute_root(value)
    local_fixed_drive(path)
    ARCHIVE.ancestors(path)
    actual = path.resolve(strict=True)
    if os.path.normcase(str(path)) != os.path.normcase(str(actual)):
        raise Refused("SCRATCH_ALIAS")
    if any(part.endswith((".", " ")) for part in path.parts[1:]):
        raise Refused("SCRATCH_ALIAS")
    for blocked in (ROOT, Path.home().resolve()):
        if actual == blocked or blocked in actual.parents:
            raise Refused("SCRATCH_NOT_DEDICATED")
    for ancestor in (path, *path.parents):
        if (ancestor / ".git").exists() or (ancestor / ".git").is_symlink():
            raise Refused("SCRATCH_IN_REPOSITORY")
    return path


def identity_check(path, expected):
    if directory_identity(path) != expected:
        raise Refused("DIRECTORY_CHANGED")


def no_case_collision(parent, name):
    # Bounded parent inspection. Never accept existing file/dir or case alias.
    with os.scandir(parent) as entries:
        for count, item in enumerate(entries):
            if count >= 4096:
                raise Refused("SCRATCH_ENTRY_LIMIT")
            if item.name.casefold() == name.casefold():
                raise Refused("DESTINATION_EXISTS")


def exact_child(parent, name):
    matches = []
    with os.scandir(parent) as entries:
        for count, item in enumerate(entries):
            if count >= 4096:
                raise Refused("SCRATCH_ENTRY_LIMIT")
            if item.name.casefold() == name.casefold():
                matches.append(item.name)
    if matches != [name]:
        raise Refused("PACK_NAME_OR_ALIAS")


def plan_for(scratch, name, ids):
    safe_name(name)
    path = local_scratch(scratch)
    no_case_collision(path, name)
    identity = directory_identity(path)
    manifest = manifest_for(ids)
    plan = {"schema": SCHEMA, "version": VERSION, "ids": ids,
            "destination_binding": sha(canonical([os.path.normcase(str(path)), name, *identity])),
            "manifest_sha256": sha(canonical(manifest)), "total_bytes": manifest["total_bytes"]}
    return path, identity, manifest, plan, sha(canonical(plan))


def write_owned(path, data, parent_id):
    with hold_dirs(path.parent):
        identity_check(path.parent, parent_id)
        ARCHIVE.write_new(path, data)
        identity_check(path.parent, parent_id)
        with windows_hold(path, False):
            if ARCHIVE.regular_bytes(path, max(len(data), 1)) != data:
                raise Mismatch("WRITE_READBACK")


def make_pack(scratch, name, ids, approved, cancel=lambda: False, *, on_reserved=None):
    parent, parent_id, manifest, _, digest = plan_for(scratch, name, ids)
    if not isinstance(approved, str) or not HEX.fullmatch(approved) or approved != digest:
        raise Refused("PLAN_HASH")
    if cancel():
        raise Cancelled("CANCELLED")
    identity_check(parent, parent_id)
    root = parent / name
    with hold_dirs(parent):
        identity_check(parent, parent_id)
        root.mkdir(exist_ok=False)  # reserve final name atomically; never overwrite/remove
        identity_check(parent, parent_id)
        root_id = directory_identity(root)
        # Internal adapters may capture the same reservation identity. Never
        # expose it in the CLI response or deterministic manifest.
        if on_reserved is not None:
            on_reserved(root_id)
    groups = sorted({row["profile"] for row in manifest["fixtures"]})
    group_ids = {}
    for group in groups:
        if cancel():
            raise Cancelled("CANCELLED_PARTIAL")
        identity_check(root, root_id)
        folder = root / group
        with hold_dirs(root):
            identity_check(root, root_id)
            folder.mkdir(exist_ok=False)
            group_ids[group] = directory_identity(folder)
    for record in manifest["fixtures"]:
        if cancel():
            raise Cancelled("CANCELLED_PARTIAL")
        identity_check(parent, parent_id)
        identity_check(root, root_id)
        data = CATALOG[record["id"]]["build"]()
        if sha(data) != record["sha256"]:
            raise Mismatch("RECIPE_CHANGED")
        write_owned(root / record["path"], data, group_ids[record["profile"]])
    if cancel():
        raise Cancelled("CANCELLED_PARTIAL")
    # Manifest last is the completed-pack marker; interrupted directories remain
    # unverified and are never reused/deleted. No cross-race replacement rename.
    write_owned(root / "manifest.json", canonical(manifest), root_id)
    verify_bytes(str(parent), name, sha(canonical(manifest)))
    return {"manifest_sha256": sha(canonical(manifest)), "files": len(manifest["fixtures"]),
            "total_bytes": manifest["total_bytes"], "status": "generated-byte-verified",
            "semantic_oracles": "not-run"}


def names_exact(path, expected):
    ARCHIVE.ancestors(path)
    found = set()
    with os.scandir(path) as rows:
        for entry in rows:
            if len(found) >= len(expected):
                raise Mismatch("PACK_LAYOUT")
            found.add(entry.name)
    if found != set(expected):
        raise Mismatch("PACK_LAYOUT")


def verify_bytes(scratch, name, expected_sha):
    parent = local_scratch(scratch)
    safe_name(name)
    exact_child(parent, name)
    root = parent / name
    root_id = directory_identity(root)
    if not isinstance(expected_sha, str) or not HEX.fullmatch(expected_sha):
        raise Refused("MANIFEST_HASH")
    raw = ARCHIVE.regular_bytes(root / "manifest.json", MAX_MANIFEST)
    if sha(raw) != expected_sha:
        raise Mismatch("MANIFEST_HASH")
    try:
        value = read_json(raw)
        ids = [r["id"] for r in value["fixtures"]]
        if not ids or ids != sorted(set(ids)) or len(ids) > len(CATALOG) or any(key not in CATALOG for key in ids):
            raise ValueError("ids")
        expected = manifest_for(ids)
        if raw != canonical(expected):
            raise ValueError("manifest content")
    except (ValueError, KeyError, TypeError, RecursionError):
        raise Mismatch("MANIFEST_CONTRACT") from None
    groups = sorted({r["profile"] for r in expected["fixtures"]})
    names_exact(root, ["manifest.json", *groups])
    for group in groups:
        names_exact(root / group, [r["filename"] for r in expected["fixtures"] if r["profile"] == group])
    for r in expected["fixtures"]:
        identity_check(root, root_id)
        data = ARCHIVE.regular_bytes(root / r["path"], MAX_FILE)
        if len(data) != r["bytes"] or sha(data) != r["sha256"] or data != CATALOG[r["id"]]["build"]() or signature(data) != r["expected_signature"]:
            raise Mismatch("FIXTURE_BYTES")
    identity_check(root, root_id)
    return root, expected


def signature(data):
    structured = STRUCTURED.signature(data)
    if structured is not None:
        return structured
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        return "zip"
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    try:
        data.decode("utf-8-sig")
        return "text"
    except UnicodeDecodeError:
        return "unknown"


def internal_observation(record, data):
    family, expected = record["family"], record["expected"]
    if family in STRUCTURED.FORMATS:
        return STRUCTURED.observation(record, data, comparison)
    if family == "png":
        try:
            from PIL import Image, __version__ as version
        except ImportError:
            return {"status": "not-run", "oracle": "Pillow", "reason": "optional-reader-unavailable"}
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                im.load()
                observed = {"size": list(im.size), "rgba": list(im.convert("RGBA").getpixel((0, 0)))}
                decoded = "pass" if im.format == "PNG" else "reject"
        except (OSError, ValueError, SyntaxError):
            decoded, observed = "reject", {}
        return comparison(record, decoded, observed, "Pillow", version, data)
    if family == "pdf":
        return {"status": "not-run", "oracle": "qpdf+Poppler", "reason": "external-review-required"}
    try:
        if family == "text":
            observed = {"lines": data.decode(expected["encoding"]).splitlines(), "encoding": expected["encoding"]}
        elif family == "csv":
            observed = {"rows": list(csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True))}
        elif family == "json":
            observed = {"value": read_json(data)}
        elif family == "zip":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                entries = z.infolist()
                if len(entries) > 4 or any(i.file_size > MAX_FILE or i.filename not in {"first.txt", "last.bin"} for i in entries):
                    raise ValueError("unexpected member")
                observed = {"method": entries[0].compress_type,
                            "members": {i.filename: z.read(i).decode("ascii") for i in entries}}
        elif family == "wav":
            with wave.open(io.BytesIO(data), "rb") as w:
                frames = w.getnframes()
                if frames > MAX_FILE//2:
                    raise ValueError("wave limit")
                samples = struct.unpack(f"<{frames}h", w.readframes(frames))
                observed = {"channels": w.getnchannels(), "rate": w.getframerate(), "frames": frames,
                            "sample_width": w.getsampwidth(), "peak": max(map(abs, samples)), "period": list(samples[:8])}
        else:
            raise Refused("UNSUPPORTED_FAMILY")
        decoded = "pass"
    except (ValueError, UnicodeError, csv.Error, zipfile.BadZipFile, EOFError, wave.Error, struct.error):
        decoded, observed = "reject", {}
    return comparison(record, decoded, observed, "python-" + family, sys.version.split()[0], data)


def comparison(record, decoded, observed, oracle, version, data):
    expected = record["expected"]
    facts = dict(observed)
    if "signature" in expected:
        facts["signature"] = signature(data)
    facts["decode"] = decoded
    passed = facts == expected
    return {"status": "pass" if passed else "fail", "oracle": oracle, "version": version,
            "expected": expected, "observed": facts}


# Only these reviewed local Windows executable byte identities may be launched
# by the explicit independent-oracle route. No arbitrary subprocess command.
# This pins the executable, not all of its vendor DLLs; use trusted existing
# installations. Cross-platform binary pins can be reviewed separately.
TOOL_PINS = {
    "qpdf": ("qpdf.exe", "fedc6f78066959f7c3d14e455a4a65d28b37ee0e9f193d5c22c630dee2afd22b", "12.4.3"),
    "pdftoppm": ("pdftoppm.exe", "7077d5be955ff8ee669f6ecd21a9e78ebdbef4d55b874f2d2f4276b1fc86633a", "26.11.0"),
    "ffprobe": ("ffprobe.exe", "ff181a5b52664aae7a9f673c3a718440706b33511e8a3e38064ff4f21f1a7bed", "9.1"),
    "sevenzip": ("7z.exe", "dc0493429fe28136fcb177a0e77c9875cbb3b0bff5f2f8eeba4df302e98cef76", "26.06"),
}


def admit_tool(id_, value):
    if value is None:
        return None
    if os.name != "nt":
        raise Refused("UNREVIEWED_ORACLE_PLATFORM")
    path = ARCHIVE.absolute_root(value)
    local_fixed_drive(path)
    ARCHIVE.ancestors(path.parent)
    basename, expected, _ = TOOL_PINS[id_]
    if path.name.casefold() != basename or path.resolve(strict=True) != path:
        raise Refused("ORACLE_PATH")
    before = path.lstat()
    if ARCHIVE.linked(before) or not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 300*1024*1024:
        raise Refused("ORACLE_FILE")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if (opened.st_dev, opened.st_ino, opened.st_size) != (before.st_dev, before.st_ino, before.st_size):
            raise Refused("ORACLE_CHANGED")
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    after = path.lstat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns) or digest != expected:
        raise Refused("ORACLE_UNREVIEWED_HASH")
    return path


def bounded_process(path, args, cancel):
    # The fixed approved executable remains read-held during process startup
    # and completion. This does not authenticate its DLLs.
    with windows_hold(path.parent, True), windows_hold(path, False):
        key = next((k for k, row in TOOL_PINS.items() if path.name.casefold() == row[0]), None)
        if key is None or admit_tool(key, str(path)) is None:
            raise Refused("ORACLE_UNREVIEWED_HASH")
        return bounded_process_held(path, args, cancel)


def bounded_process_held(path, args, cancel):
    if cancel():
        raise Cancelled("CANCELLED")
    env = {k: v for k, v in os.environ.items() if k.upper() in {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "COMSPEC", "TEMP", "TMP"}}
    proc = subprocess.Popen([str(path), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, cwd=str(path.parent), env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    output = []
    errors = []
    def reader():
        try:
            output.append(proc.stdout.read(MAX_OUTPUT+1))
        except OSError as exc:
            errors.append(type(exc).__name__)
    t = threading.Thread(target=reader, daemon=True)
    t.start()
    try:
        import time
        deadline = time.monotonic() + TIMEOUT
        while t.is_alive() or proc.poll() is None:
            if cancel():
                raise Cancelled("CANCELLED")
            if time.monotonic() >= deadline:
                raise Refused("ORACLE_TIMEOUT")
            if output and len(output[0]) > MAX_OUTPUT:
                raise Refused("ORACLE_OUTPUT_LIMIT")
            if t.is_alive():
                t.join(.05)
            else:
                time.sleep(.02)
        if errors or not output or len(output[0]) > MAX_OUTPUT:
            raise Refused("ORACLE_OUTPUT_LIMIT")
        return proc.returncode, output[0]
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)
        t.join(5)
        proc.stdout.close()


def external_receipt(record, root, tools, cancel):
    path = root / record["path"]
    with hold_dirs(path.parent), windows_hold(path, False):
        return external_receipt_held(record, root, tools, cancel)


def external_receipt_held(record, root, tools, cancel):
    path = root / record["path"]
    before = ARCHIVE.regular_bytes(path, MAX_FILE)
    if sha(before) != record["sha256"]:
        raise Mismatch("FIXTURE_BYTES")
    family = record["family"]
    if family not in ("pdf", "zip", "wav"):
        return []
    needed = {"pdf": ["qpdf", "pdftoppm"], "zip": ["sevenzip"], "wav": ["ffprobe"]}[family]
    receipts = []
    expected = record["expected"]
    for key in needed:
        tool = tools.get(key)
        base = {"oracle": key, "version": TOOL_PINS[key][2], "executable_sha256": TOOL_PINS[key][1]}
        if tool is None:
            receipts.append({**base, "status": "not-run", "reason": "approved-local-tool-not-selected"})
            continue
        try:
            if key == "qpdf":
                code, _ = bounded_process(tool, ["--check", str(path)], cancel)
                # Reject fixture must return the actual error exit (not mere warnings).
                ok = code == (0 if expected["decode"] == "pass" else 2)
                observed = {"exit": code, "structural_check": "pass" if code == 0 else "reject"}
                if expected["decode"] == "pass" and code == 0:
                    page_code, page_data = bounded_process(tool, ["--show-npages", str(path)], cancel)
                    observed["pages"] = int(page_data.strip()) if page_code == 0 else None
                    ok = ok and observed["pages"] == expected["pages"]
            elif key == "pdftoppm":
                # Output only a small single PPM on stdout. No file output or sample execution.
                code, data = bounded_process(tool, ["-r", "72", "-singlefile", "-aa", "no", "-aaVector", "no", str(path)], cancel)
                if expected["decode"] == "reject":
                    ok, observed = code == 1 and not data, {"exit": code, "render": "reject" if code == 1 and not data else "unexpected"}
                else:
                    match = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
                    if code != 0 or not match:
                        ok, observed = False, {"exit": code, "render": "invalid"}
                    else:
                        width, height = (int(x) for x in match.groups())
                        pixels = data[match.end():]
                        def pixel(xy):
                            x, y = xy
                            index = (y*width+x)*3
                            return list(pixels[index:index+3])
                        red = pixel(expected["pixel_red"])
                        white = pixel(expected["pixel_white"])
                        ok = [width, height] == expected["points"] and len(pixels) == width*height*3 and red == [255, 0, 0] and white == [255, 255, 255]
                        observed = {"exit": code, "dimensions": [width, height], "red": red, "white": white}
            elif key == "sevenzip":
                code, _ = bounded_process(tool, ["t", "-tzip", "-bd", "-bso0", "-bsp0", "-bse0", "--", str(path)], cancel)
                ok = code == (0 if expected["decode"] == "pass" else 2)
                observed = {"exit": code, "archive_test": "pass" if code == 0 else "reject"}
            else:
                code, data = bounded_process(tool, ["-v", "error", "-protocol_whitelist", "file", "-show_streams", "-of", "json", str(path)], cancel)
                value = read_json(data)
                streams = value.get("streams", [])
                stream = streams[0] if len(streams) == 1 else {}
                observed = {"exit": code, "stream_count": len(streams), "codec": stream.get("codec_name"), "rate": stream.get("sample_rate"),
                            "channels": stream.get("channels"), "duration_ts": stream.get("duration_ts")}
                ok = code == 0 and len(streams) == 1 and stream.get("codec_name") == "pcm_s16le" and stream.get("sample_rate") == str(expected["rate"]) and stream.get("channels") == expected["channels"] and stream.get("duration_ts") == expected["frames"]
            receipts.append({**base, "status": "pass" if ok else "fail", "observed": observed})
        except (OSError, ValueError, TypeError, Refused, RecursionError):
            receipts.append({**base, "status": "fail", "reason": "oracle-failed-or-invalid-response"})
        after = ARCHIVE.regular_bytes(path, MAX_FILE)
        if after != before:
            raise Mismatch("FIXTURE_CHANGED_DURING_ORACLE")
    return receipts


def semantic_verify(scratch, name, manifest_sha, tool_paths, cancel=lambda: False):
    root, manifest = verify_bytes(scratch, name, manifest_sha)
    tools = {key: admit_tool(key, tool_paths.get(key)) for key in TOOL_PINS}
    scratch_path = root.parent
    if any(path is not None and (scratch_path == path or scratch_path in path.parents or ROOT in path.parents) for path in tools.values()):
        raise Refused("ORACLE_INSIDE_SCRATCH_OR_REPOSITORY")
    results = []
    for record in manifest["fixtures"]:
        if cancel():
            raise Cancelled("CANCELLED")
        path = root / record["path"]
        with hold_dirs(path.parent), windows_hold(path, False):
            data = ARCHIVE.regular_bytes(path, MAX_FILE)
            if (len(data) != record["bytes"] or sha(data) != record["sha256"]
                    or data != CATALOG[record["id"]]["build"]() or signature(data) != record["expected_signature"]):
                raise Mismatch("FIXTURE_CHANGED_BEFORE_PARSER")
            receipts = [] if record["family"] == "pdf" else [internal_observation(record, data)]
            receipts.extend(external_receipt_held(record, root, tools, cancel))
            if ARCHIVE.regular_bytes(path, MAX_FILE) != data:
                raise Mismatch("FIXTURE_CHANGED_DURING_ORACLE")
        statuses = {r["status"] for r in receipts}
        status = "fail" if "fail" in statuses else "not-run" if "not-run" in statuses or not receipts else "pass"
        results.append({"id": record["id"], "status": status, "oracles": receipts,
                        "expected_signature": record["expected_signature"], "observed_signature": signature(data),
                        "verified_validity": "valid-verified" if status == "pass" and record["validity"] == "valid-structural-only" else record["validity"]})
    verify_bytes(scratch, name, manifest_sha)
    return {"manifest_sha256": manifest_sha, "results": results, "byte_verification": "pass"}


def main(argv=None):
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    list_parser = sub.add_parser("list", help="Read-only fixed fixture catalog")
    list_parser.add_argument("--profile", choices=PROFILES, default="all")
    detail = sub.add_parser("describe", help="Read-only exact fixture ID")
    detail.add_argument("fixture")
    for command in ("plan", "generate"):
        target = sub.add_parser(command, help="Read-only plan" if command == "plan" else "Create one explicitly approved new scratch child")
        target.add_argument("--scratch-root", required=True)
        target.add_argument("--name", required=True)
        target.add_argument("--profile", choices=PROFILES, default="core")
        target.add_argument("--select", help="Comma-separated exact fixture IDs")
        if command == "generate":
            target.add_argument("--approve-plan", required=True)
    verify = sub.add_parser("verify", help="Read-only exact generated pack verification")
    verify.add_argument("--scratch-root", required=True)
    verify.add_argument("--name", required=True)
    verify.add_argument("--manifest-sha256", required=True)
    verify.add_argument("--oracle", choices=("bytes", "independent"), default="bytes")
    for key in TOOL_PINS:
        verify.add_argument("--"+key, help="Explicit approved full path; exact reviewed executable hash required")
    try:
        args = parser.parse_args(argv)
        if args.command == "list":
            result = {"fixtures": [describe(CATALOG[k]) for k in selected(args.profile, None)]}
        elif args.command == "describe":
            if args.fixture not in CATALOG:
                raise Refused("FIXTURE_ID")
            result = describe(CATALOG[args.fixture])
        elif args.command in ("plan", "generate"):
            ids = selected(args.profile, args.select)
            if args.command == "plan":
                _, _, manifest, plan, digest = plan_for(args.scratch_root, args.name, ids)
                result = {"plan": plan, "plan_sha256": digest, "manifest": manifest, "status": "no-write"}
            else:
                result = make_pack(args.scratch_root, args.name, ids, args.approve_plan)
        elif args.oracle == "bytes":
            if any(getattr(args, key) is not None for key in TOOL_PINS):
                raise Refused("ORACLE_MODE")
            _, manifest = verify_bytes(args.scratch_root, args.name, args.manifest_sha256)
            result = {"status": "byte-verified", "semantic_oracles": "not-run", "fixtures": len(manifest["fixtures"]), "manifest_sha256": args.manifest_sha256}
        else:
            result = semantic_verify(args.scratch_root, args.name, args.manifest_sha256, {key:getattr(args,key) for key in TOOL_PINS})
            statuses = {row["status"] for row in result["results"]}
            status = 1 if "fail" in statuses else 3 if "not-run" in statuses else 0
            print(json.dumps(result, ensure_ascii=True, sort_keys=True))
            return status
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 0
    except Mismatch as exc:
        print(json.dumps({"status":"mismatch", "code":str(exc)}))
        return 1
    except (Cancelled, KeyboardInterrupt):
        print(json.dumps({"status":"cancelled", "code":"CANCELLED", "partial_pack_may_remain":True}))
        return 4
    except (Refused, ARCHIVE.InputError, ARCHIVE.Finding) as exc:
        print(json.dumps({"status":"refused", "code":getattr(exc, "code", str(exc))}))
        return 2
    except (OSError, ValueError, UnicodeError, RecursionError):
        print(json.dumps({"status":"refused", "code":"INPUT_OR_IO"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
