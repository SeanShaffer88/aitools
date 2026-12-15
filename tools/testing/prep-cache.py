#!/usr/bin/env python3
"""Cache a normalized index of explicitly selected synthetic fixture records."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

SCHEMA = 1
GENERATOR_VERSION = "1"
CACHE = ".prep-cache"
MAX_SOURCES, MAX_SOURCE_BYTES = 16, 64 * 1024
MAX_ENTRY_BYTES, MAX_ENTRIES = 2 * 1024 * 1024, 64
NAME = re.compile(r"[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*\Z")
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
DEVICES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)),
           *(f"LPT{i}" for i in range(10))}


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check(path, *, directory=False, missing=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        if missing:
            return False
        raise
    correct_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (not correct_type or getattr(info, "st_file_attributes", 0) & 0x400
            or (not directory and info.st_nlink != 1)):
        raise ValueError("links, reparse points, and special files are not allowed")
    return True


def read_bounded(path, limit):
    check(path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                or getattr(opened, "st_file_attributes", 0) & 0x400):
            raise ValueError("expected an ordinary file")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("file exceeds byte limit")
    return data


def source_path(root, name):
    parts = name.split("/")
    if (len(parts) > 8 or len(name) > 180 or not name.endswith(".txt")
            or any(not NAME.fullmatch(part) or part.split(".")[0].upper() in DEVICES
                   for part in parts)):
        raise ValueError("use a relative .txt path with ordinary ASCII components")
    path = root
    for part in parts[:-1]:
        path /= part
        check(path, directory=True)
    return path / parts[-1]


def generate(sources, mode):
    index = {}
    for name, data in sources.items():
        records = set()
        for line in data.decode("ascii").splitlines():
            token = line.strip()
            if not token:
                continue
            if not TOKEN.fullmatch(token):
                raise ValueError("fixture lines must contain only synthetic identifiers")
            records.add(token.lower() if mode == "lower" else token)
            if len(records) > 512:
                raise ValueError("fixture exceeds 512 distinct identifiers")
        index[name] = sorted(records)
    return index


def load_entry(entry, key, names, mode):
    # Reject linked entries rather than trying to repair them.
    if not check(entry, missing=True):
        return None
    try:
        item = json.loads(read_bounded(entry, MAX_ENTRY_BYTES))
        index = item["index"]
        if (type(item["schema"]) is not int or item["schema"] != SCHEMA or item["key"] != key
                or set(item) != {"schema", "key", "index", "sha256"}
                or not isinstance(index, dict) or set(index) != set(names)
                or any(not isinstance(records, list) or len(records) > 512
                       or any(not isinstance(s, str) or not TOKEN.fullmatch(s)
                              or (mode == "lower" and s != s.lower()) for s in records)
                       or sorted(set(records)) != records for records in index.values())
                or item["sha256"] != digest(json_bytes(index))):
            return None
        return index
    except (KeyError, TypeError, ValueError, RecursionError):
        return None


def save(entry, key, index):
    # Limit the number of entries. Never evict or recursively clean up.
    if not check(entry, missing=True):
        with os.scandir(entry.parent) as items:
            if sum(1 for _, _item in zip(range(MAX_ENTRIES), items)) == MAX_ENTRIES:
                return False
    payload = json_bytes({"schema": SCHEMA, "key": key, "index": index,
                          "sha256": digest(json_bytes(index))})
    with tempfile.NamedTemporaryFile(dir=entry.parent, prefix=".write-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(payload)
            stream.close()
            check(entry.parent, directory=True)
            check(entry, missing=True)
            os.replace(temporary, entry)
        finally:
            temporary.unlink(missing_ok=True)
    return True


def run(root, names, mode, rebuild):
    if not 1 <= len(names) <= MAX_SOURCES or len({n.lower() for n in names}) != len(names):
        raise ValueError("supply 1 to 16 unique fixture paths")
    # Do not resolve away symlinks. Check each component of the absolute path.
    if root.drive.startswith("\\\\") or ".." in root.parts:
        raise ValueError("use a local workspace without parent traversal")
    root = root.absolute()
    if root.drive.startswith("\\\\"):
        raise ValueError("use a local workspace, not a UNC path")
    for path in (*reversed(root.parents), root):
        check(path, directory=True)
    sources = {name: read_bounded(source_path(root, name), MAX_SOURCE_BYTES)
               for name in sorted(names)}
    key = digest(json_bytes({"schema": SCHEMA, "generator": GENERATOR_VERSION,
                             "platform": sys.platform, "case": mode,
                             "sources": {name: digest(data) for name, data in sources.items()}}))
    cache = root / CACHE
    cache.mkdir(exist_ok=True)
    check(cache, directory=True)
    entry = cache / (key + ".json")
    index = None if rebuild else load_entry(entry, key, sources, mode)
    if index is not None:
        state = "hit"
    else:
        index = generate(sources, mode)
        state = "rebuilt" if rebuild else "miss"
        if not save(entry, key, index):
            state = "uncached"
    return {"key": key, "cache": state, "fixture_index": index}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="trusted local fixture workspace")
    parser.add_argument("--source", action="append", required=True, help="relative synthetic .txt file, repeatable")
    parser.add_argument("--case", choices=("preserve", "lower"), default="preserve")
    parser.add_argument("--rebuild", action="store_true", help="ignore a valid cached result")
    args = parser.parse_args()
    try:
        print(json_bytes(run(args.root, args.source, args.case, args.rebuild)).decode("ascii"))
    except (OSError, ValueError) as error:
        print(f"prep-cache: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
