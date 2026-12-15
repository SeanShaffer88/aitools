#!/usr/bin/env python3
"""Create or check a synthetic three-file transfer recovery fixture."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

SOURCE = {"a-clean.txt": b"clean file A\n", "b-conflict.txt": b"good file B\n",
          "c-conflict.txt": b"good file C\n"}
BLOCKERS = {"b-conflict.txt": b"keep file B\n", "c-conflict.txt": b"keep file C\n"}
PHASES = {
    "initial": set(),
    "first-copy": {"a-clean.txt"},
    "first-retry": {"a-clean.txt", "b-conflict.txt"},
    "second-retry": set(SOURCE),
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def init() -> Path:
    root = Path(tempfile.mkdtemp(prefix="transfer-recovery-"))
    for name, files in (("source", SOURCE), ("destination", BLOCKERS)):
        folder = root / name
        folder.mkdir()
        for filename, data in files.items():
            with (folder / filename).open("xb") as handle:
                handle.write(data)
    return root


def check(root: Path, phase: str) -> list[dict]:
    completed = PHASES[phase]
    expected_destination = BLOCKERS | {name: SOURCE[name] for name in completed}
    return check_layout(root, {"source": SOURCE, "destination": expected_destination})


def check_layout(root: Path, layout: dict[str, dict[str, bytes]]) -> list[dict]:
    checks = []
    for directory, expected in layout.items():
        folder = root / directory
        try:
            actual_names = {item.name for item in folder.iterdir()}
            for name in sorted(actual_names - expected.keys()):
                checks.append({"path": f"{directory}/{name}", "status": "unexpected"})
        except OSError:
            checks.append({"path": directory, "status": "unavailable"})
            continue
        for name, content in sorted(expected.items()):
            path = folder / name
            actual = None
            status = "not-regular-file"
            try:
                if path.is_file() and not path.is_symlink():
                    with path.open("rb") as handle:
                        data = handle.read(len(content) + 1)
                    if len(data) > len(content):
                        status = "too-large"
                    else:
                        actual = digest(data)
                        status = "match" if actual == digest(content) else "different"
            except OSError:
                status = "unavailable"
            checks.append({"path": f"{directory}/{name}", "status": status,
                           "expected_sha256": digest(content), "actual_sha256": actual})
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("init", help="Create a new fixture in the system temporary folder.")
    verify = sub.add_parser("check", help="Check a fixture without writing to it.")
    verify.add_argument("root", type=Path)
    verify.add_argument("phase", choices=PHASES)
    args = parser.parse_args()
    try:
        if args.action == "init":
            print(init())
            return 0
        checks = check(args.root, args.phase)
    except OSError as error:
        print(f"Fixture error: {error}", file=sys.stderr)
        return 2
    passed = all(row["status"] == "match" for row in checks)
    print(json.dumps({"phase": args.phase, "passed": passed, "checks": checks}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
