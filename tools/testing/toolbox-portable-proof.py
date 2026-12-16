"""Take or compare local PortableProof reports without running the app."""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

sys.dont_write_bytecode = True
from toolbox_run_control import audited_external, real_path

ENTRIES = 4096
ROOT_BYTES = 512 * 1024 * 1024
REPORT_BYTES = 4 * 1024 * 1024
REG_BYTES = 512 * 1024


def check_tree(root):
    todo = [root]
    entries = size = 0
    while todo:
        current = todo.pop()
        with os.scandir(current) as listing:
            for item in listing:
                entries += 1
                path = Path(item.path)
                info = path.lstat()
                if entries > ENTRIES or len(path.relative_to(root).as_posix()) > 480:
                    raise ValueError("The sample folder exceeds the file or path limit")
                if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                    raise ValueError("The sample folder contains a link or a reparse point")
                if stat.S_ISDIR(info.st_mode):
                    todo.append(path)
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    size += info.st_size
                    if size > ROOT_BYTES:
                        raise ValueError("The sample folder exceeds 512 MiB")
                else:
                    raise ValueError("The sample folder contains a hard link or special file")
    return entries


def report_path(path, root=None):
    if not path.is_absolute() or path.suffix.casefold() != ".json" or ".." in path.parts:
        raise ValueError("Choose an absolute path for a new JSON report")
    parent = real_path(path.parent, directory=True)
    if root is not None and (parent == root or root in parent.parents):
        raise ValueError("Save the report outside the sample folder")
    if (any(c in path.name for c in r'\/:*?"<>|')
            or re.match(r"(?i)^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)", path.name)):
        raise ValueError("The report name is not a normal file name")
    target = parent / path.name
    if os.path.lexists(target):
        raise ValueError("The report already exists")
    return target


def regular_input(path, suffix, maximum):
    actual = real_path(path)
    info = actual.stat()
    if actual.suffix.casefold() != suffix or info.st_size > maximum or info.st_nlink != 1:
        raise ValueError("Incorrect input type, hard link, or input too large")
    return actual


def child(package_root, args):
    root = real_path(package_root, directory=True)
    for name in ("__main__.py", "__init__.py", "cli.py", "core.py"):
        real_path(root / "portableproof" / name)
    command = [str(Path(sys.executable).resolve()), "-E", "-s", "-B", "-X", "utf8",
               "-m", "portableproof", *map(str, args)]
    with audited_external(command, cwd=root) as event:
        try:
            proc = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  check=False, timeout=60)
        except subprocess.TimeoutExpired:
            event.update(status="timed_out", exit_code=124)
            raise ValueError("PortableProof reached its time limit") from None
        event.update(status="finished", exit_code=proc.returncode)
    if proc.returncode not in (0, 3) or len(proc.stdout) > REPORT_BYTES:
        raise ValueError("PortableProof could not produce a bounded report")
    data = json.loads(proc.stdout)
    if type(data) is not dict:
        raise ValueError("PortableProof returned an invalid report")
    return proc.stdout, proc.returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", required=True, type=Path, help="Folder that holds the pinned portableproof module")
    sub = parser.add_subparsers(dest="action", required=True)
    snap = sub.add_parser("snapshot", help="Read one bounded sample folder")
    snap.add_argument("--root", required=True, type=Path)
    snap.add_argument("--report", required=True, type=Path)
    snap.add_argument("--registry-export", action="append", type=Path, default=[])
    diff = sub.add_parser("diff", help="Compare two saved JSON snapshots")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "diff":
            before, after = (regular_input(p, ".json", REPORT_BYTES) for p in (args.before, args.after))
            data, result = child(args.package_root, ["diff", before, after, "--format", "json"])
            sys.stdout.buffer.write(data)
            return result
        root = real_path(args.root, directory=True)
        target = report_path(args.report, root)
        if len(args.registry_export) > 4:
            raise ValueError("Choose no more than four registry export files")
        exports = [regular_input(p, ".reg", REG_BYTES) for p in args.registry_export]
        count = check_tree(root)
        data, result = child(args.package_root, ["snapshot", root, "--format", "json",
                                                *[v for p in exports for v in ("--reg", p)]])
        if result:
            raise ValueError("PortableProof did not complete the snapshot")
        # The app's files are never written. This report is new and outside the app.
        with target.open("xb") as stream:
            stream.write(data)
        print(json.dumps({"schema": 1, "status": "recorded", "report": str(target),
                          "entries_checked": count, "app_started": False,
                          "sample_files_written": False}, ensure_ascii=True))
        return 0
    except (OSError, ValueError, RecursionError) as exc:
        print(json.dumps({"schema": 1, "status": "refused", "reason": str(exc),
                          "app_started": False, "sample_files_written": False}, ensure_ascii=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
