#!/usr/bin/env python3
"""Compare command stdout against a golden snapshot file, or update the snapshot."""
import argparse
import difflib
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description="Golden snapshot test runner.")
    ap.add_argument("--golden", required=True)
    ap.add_argument("--update", action="store_true")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd:
        ap.error("Provide command after --")

    actual = subprocess.check_output(cmd, text=True).replace("\r\n", "\n")
    gpath = Path(args.golden)
    if args.update:
        gpath.parent.mkdir(parents=True, exist_ok=True)
        gpath.write_text(actual, encoding="utf-8", newline="\n")
        print(f"UPDATED {gpath}")
        return 0
    if not gpath.is_file():
        print(f"FAIL: golden file missing: {gpath}", file=sys.stderr)
        return 1
    expected = gpath.read_text(encoding="utf-8").replace("\r\n", "\n")
    if actual != expected:
        diff = "".join(difflib.unified_diff(expected.splitlines(True), actual.splitlines(True), fromfile=str(gpath), tofile="actual"))
        print(diff, file=sys.stderr)
        return 1
    print(f"OK   golden match: {gpath}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
