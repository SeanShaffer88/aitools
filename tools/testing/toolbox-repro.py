"""Reduce a Python parser failure without importing or running the source."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import stat
import sys

MAX_BYTES = 32 * 1024
MAX_LINES = 500
VERSION = 1


def safe_source(root, relative):
    root = root.resolve(strict=True)
    if not root.is_dir() or relative.is_absolute() or not relative.parts:
        raise ValueError("specify a relative Python file under the project folder")
    if relative.suffix.lower() != ".py" or any(
        part in {".", ".."} or ":" in part or part.startswith(".")
        for part in relative.parts
    ):
        raise ValueError("refuse hidden, parent or non-Python paths")
    item = root
    for part in relative.parts:
        item = item / part
        info = item.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("refuse link and reparse paths")
    if not stat.S_ISREG(info.st_mode) or not item.resolve(strict=True).is_relative_to(root):
        raise ValueError("source must be a regular file under the project folder")
    with item.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("source exceeds the 32 KiB limit")
    source = data.decode("utf-8-sig")
    if len(source.splitlines()) > MAX_LINES or "\x00" in source:
        raise ValueError("source exceeds the line limit or contains NUL")
    return source


def failure(source):
    try:
        ast.parse(source, filename="<repro>")
    except SyntaxError as exc:
        if exc.lineno is not None and exc.text:
            # Keep the same parser error on the same source text, not only the same error class.
            return type(exc).__name__, exc.msg, exc.text.rstrip("\r\n")
    return None


def shrink(source, ceiling):
    initial = failure(source)
    lines = source.splitlines(keepends=True)
    steps = 0
    if initial is None:
        return None, 0, False
    chunks = 2
    finished = False
    while len(lines) > 1 and steps < ceiling:
        width = (len(lines) + chunks - 1) // chunks
        reduced = False
        for start in range(0, len(lines), width):
            if steps == ceiling:
                break
            candidate = lines[:start] + lines[start + width:]
            if not candidate:
                continue
            steps += 1
            if failure("".join(candidate)) == initial:
                lines = candidate
                chunks = max(2, chunks - 1)
                reduced = True
                break
        if reduced:
            continue
        if width == 1 and steps < ceiling:
            finished = True
            break
        chunks = min(len(lines), chunks * 2)
    return "".join(lines), steps, finished or len(lines) == 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--file", required=True, type=Path, help="explicit relative .py file")
    parser.add_argument("--max-attempts", default=64, type=int, choices=range(1, 257),
                        metavar="1..256")
    args = parser.parse_args(argv)
    try:
        source = safe_source(args.root, args.file)
        original = failure(source)
        candidate, attempts, finished = shrink(source, args.max_attempts)
        verified = candidate is not None and original == failure(candidate)
        result = {
            "schema": VERSION,
            "predicate": "python-ast-syntax-error",
            "python_version": ".".join(map(str, sys.version_info[:3])),
            "status": "verified-parser-repro" if verified else "no-supported-failure",
            "attempts": attempts,
            "single_line_removal_checked": finished,
            "original_lines": len(source.splitlines()),
            "candidate_lines": len(candidate.splitlines()) if verified else None,
            "fixture": candidate if verified else None,
            "diagnostic": {"type": original[0], "message": original[1],
                           "sha256": hashlib.sha256(json.dumps(original).encode()).hexdigest()}
                          if verified else None,
            "limits": "Checks only the local Python parser. Does not run code or prove a runtime failure.",
        }
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))
        return 0 if verified else 1
    except (ValueError, OSError, RecursionError) as exc:
        print(json.dumps({"schema": VERSION, "status": "invalid-input", "reason": str(exc)}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
