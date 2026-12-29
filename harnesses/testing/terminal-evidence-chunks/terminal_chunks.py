"""Bounded synthetic terminal evidence exchange. No remote or process control."""
from __future__ import annotations

import argparse
import base64
import hashlib
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 8192
CHUNK_WIDTH = 64
MAX_B64 = ((MAX_BYTES + 2) // 3) * 4
MAX_TRANSCRIPT = 18000
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
             *(f"lpt{i}" for i in range(1, 10))}


def leaf(name: str) -> str:
    if (type(name) is not str or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", name)
            or name.endswith(".") or name.split(".", 1)[0] in _RESERVED):
        raise ValueError("Expected one ordinary lowercase synthetic filename.")
    return name


def digest_pin(value: str) -> str:
    if type(value) is not str or not re.fullmatch(r"[0-9a-fA-F]{64}", value) or value == "0"*64:
        raise ValueError("An independent nonzero SHA-256 pin is required.")
    return value.lower()


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def encode(raw: bytes, name: str, expected_sha: str) -> str:
    name, expected_sha = leaf(name), digest_pin(expected_sha)
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BYTES or sha(raw) != expected_sha:
        raise ValueError("Input size or SHA-256 differs from the declared evidence.")
    data = base64.b64encode(raw).decode("ascii")
    parts = [data[i:i+CHUNK_WIDTH] for i in range(0, len(data), CHUNK_WIDTH)]
    lines = [f"EVIDENCE_FILE {name}", f"EVIDENCE_BYTES {len(raw)}",
             f"EVIDENCE_B64 {len(data)}", f"EVIDENCE_CHUNKS {len(parts):03d}",
             f"EVIDENCE_SHA256 {expected_sha}"]
    lines += [f"C{i:03d}/{len(parts):03d}:{len(part):02d}:{part}"
              for i, part in enumerate(parts, 1)]
    return "\n".join(lines + [f"EVIDENCE_END {name}"]) + "\n"


def recover(transcript: bytes, name: str, expected_sha: str) -> bytes:
    """Validate all lines, lengths, order and canonical Base64 without file access."""
    name, expected_sha = leaf(name), digest_pin(expected_sha)
    if type(transcript) is not bytes or not 0 < len(transcript) <= MAX_TRANSCRIPT:
        raise ValueError("Transcript is outside the bounded size.")
    text = transcript.decode("ascii")
    if "\r" in text:
        # Permit a normal CRLF copy, never stray carriage returns or mixed endings.
        if "\r" in text.replace("\r\n", "") or "\n" in text.replace("\r\n", ""):
            raise ValueError("Unexpected transcript line endings.")
        text = text.replace("\r\n", "\n")
    lines = text.removesuffix("\n").split("\n")
    if len(lines) < 7:
        raise ValueError("Incomplete transcript.")

    def number(index: int, prefix: str, pattern: str) -> int:
        m = re.fullmatch(prefix + pattern, lines[index])
        if not m:
            raise ValueError("Malformed numeric header.")
        return int(m.group(1))

    n = number(1, "EVIDENCE_BYTES ", r"([1-9][0-9]{0,3})")
    encoded_n = number(2, "EVIDENCE_B64 ", r"([1-9][0-9]{0,4})")
    count = number(3, "EVIDENCE_CHUNKS ", r"([0-9]{3})")
    if (lines[0] != f"EVIDENCE_FILE {name}" or lines[-1] != f"EVIDENCE_END {name}"
            or lines[4] != f"EVIDENCE_SHA256 {expected_sha}"
            or not 1 <= n <= MAX_BYTES or not 1 <= encoded_n <= MAX_B64
            or encoded_n != ((n+2)//3)*4
            or count != (encoded_n+CHUNK_WIDTH-1)//CHUNK_WIDTH or len(lines) != count+6):
        raise ValueError("Filename, size, chunk count or independent hash differs.")
    parts = []
    for i, line in enumerate(lines[5:-1], 1):
        width = min(CHUNK_WIDTH, encoded_n-(i-1)*CHUNK_WIDTH)
        prefix = f"C{i:03d}/{count:03d}:{width:02d}:"
        if not line.startswith(prefix):
            raise ValueError("Missing, repeated, truncated or reordered chunk.")
        part = line[len(prefix):]
        if len(part) != width or not re.fullmatch(r"[A-Za-z0-9+/=]+", part):
            raise ValueError("Invalid chunk size or characters.")
        parts.append(part)
    encoded = "".join(parts)
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) != n or base64.b64encode(raw).decode("ascii") != encoded or sha(raw) != expected_sha:
        raise ValueError("Noncanonical Base64, wrong size or wrong evidence hash.")
    return raw


def ordinary(info: os.stat_result) -> bool:
    return not (getattr(info, "st_file_attributes", 0) & 0x400)


def safe_root(raw: str) -> Path:
    # Refuse UNC, device, relative or mapped paths before path probing.
    path = Path(raw)
    if not path.is_absolute() or path == path.parent or ".." in path.parts:
        raise ValueError("Use one absolute ordinary synthetic evidence directory.")
    if os.name == "nt":
        import ctypes
        if (not re.fullmatch(r"[a-zA-Z]:", path.drive) or ":" in str(path)[2:]
                or any(part.endswith((" ", ".")) for part in path.parts[1:])):
            raise ValueError("Only fixed-drive local paths are supported.")
        if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(path.anchor)) != 3:
            raise ValueError("The evidence drive is not a fixed local drive.")
    elif str(path).startswith("//"):
        raise ValueError("Ambiguous root.")
    for component in reversed((path, *path.parents)):
        st = component.lstat()
        if not stat.S_ISDIR(st.st_mode) or not ordinary(st):
            raise ValueError("Linked or nonordinary evidence directory refused.")
    return path


def file_state(st: os.stat_result) -> tuple:
    if not ordinary(st) or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or not st.st_ino:
        raise ValueError("Only ordinary single-link files are supported.")
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)


def read_held(root: Path, name: str, limit: int) -> bytes:
    root = safe_root(str(root))
    path = root / leaf(name)
    before = file_state(path.lstat())
    if not 0 < before[2] <= limit:
        raise ValueError("Input size outside limit.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if file_state(os.fstat(stream.fileno())) != before:
            raise ValueError("Input identity changed before read.")
        raw = stream.read(limit+1)
        if (len(raw) != before[2] or file_state(os.fstat(stream.fileno())) != before
                or file_state(path.lstat()) != before):
            raise ValueError("Input changed during bounded read.")
    return raw


def recover_file(root: Path, transcript_name: str, name: str, expected_sha: str) -> None:
    if leaf(transcript_name) == leaf(name):
        raise ValueError("Transcript and output must be distinct filenames.")
    raw = recover(read_held(root, transcript_name, MAX_TRANSCRIPT), name, expected_sha)
    # Recheck scope, then create only the caller's exact output leaf. No overwrite.
    root = safe_root(str(root))
    dest = root / name
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(dest, flags, 0o600), "wb") as stream:
        if stream.write(raw) != len(raw):
            raise ValueError("Incomplete output write.")
        stream.flush()
        os.fsync(stream.fileno())
    if read_held(root, name, MAX_BYTES) != raw:
        raise ValueError("Output verification failed; preserve and review the result.")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    for mode in ("emit", "recover"):
        q = sub.add_parser(mode)
        q.add_argument("--root", required=True, help="Existing absolute local synthetic evidence directory")
        q.add_argument("--name", required=True, help="Exact filename allowlisted by caller")
        q.add_argument("--sha256", required=True, help="Independent expected SHA-256 of original evidence bytes")
        q.add_argument("--synthetic", action="store_true", required=True,
                       help="Confirm only explicitly approved synthetic bytes are involved")
        if mode == "recover":
            q.add_argument("--transcript", required=True, help="Exact separate transcript filename in root")
    args = p.parse_args(argv)
    try:
        root = safe_root(args.root)
        name, expected_sha = leaf(args.name), digest_pin(args.sha256)
        if args.command == "emit":
            print(encode(read_held(root, name, MAX_BYTES), name, expected_sha), end="")
        else:
            recover_file(root, args.transcript, name, expected_sha)
            print(f"EXACT_BYTES_RECOVERED {name} {expected_sha}")
        return 0
    except (OSError, ValueError, UnicodeError):
        # Deliberately withhold arbitrary path or input bytes.
        print("HOLD: unsafe scope, malformed transcript, identity mismatch or I/O failure.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
