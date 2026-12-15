#!/usr/bin/env python3
"""Create or inspect a synthetic two-destination Move safety fixture."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

from transfer_recovery_fixture import check_layout

NAME = "move-sample.bin"
ORIGINAL = b"test bytes A"
CHANGED = b"test bytes X"
CONFLICT = b"test bytes B"
# Source, first destination, second destination.
PHASES = {
    "initial": (ORIGINAL, None, CONFLICT),
    "partial": (ORIGINAL, ORIGINAL, CONFLICT),
    "ready": (ORIGINAL, ORIGINAL, ORIGINAL),
    "changed-source": (CHANGED, ORIGINAL, ORIGINAL),
    "changed-destination": (ORIGINAL, ORIGINAL, CHANGED),
    "complete": (None, ORIGINAL, ORIGINAL),
}
FOLDERS = ("source", "first", "second")
SEEDS = ("initial", "ready", "changed-source", "changed-destination")


def expected(phase: str) -> dict[str, dict[str, bytes]]:
    return {folder: {} if data is None else {NAME: data}
            for folder, data in zip(FOLDERS, PHASES[phase])}


def init(seed: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix="move-recovery-"))
    for folder, files in expected(seed).items():
        out = root / folder
        out.mkdir()
        for name, data in files.items():
            with (out / name).open("xb") as file:
                file.write(data)
    return root


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    seed = sub.add_parser("init", help="Create a new temporary fixture.")
    seed.add_argument("--seed", choices=SEEDS, default="initial")
    verify = sub.add_parser("check", help="Verify SHA-256 without writing.")
    verify.add_argument("root", type=Path)
    verify.add_argument("phase", choices=PHASES)
    args = parser.parse_args()
    try:
        if args.action == "init":
            print(init(args.seed))
            return 0
        checks = check_layout(args.root, expected(args.phase))
    except OSError as error:
        print(f"Fixture error: {error}", file=sys.stderr)
        return 2
    passed = all(row["status"] == "match" for row in checks)
    print(json.dumps({"phase": args.phase, "passed": passed, "checks": checks}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
