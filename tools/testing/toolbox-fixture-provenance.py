#!/usr/bin/env python3
"""Describe reviewed synthetic fixture inputs without editing them."""
import argparse
import hashlib
import json
import stat
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "fixtures/testing/toolbox-fixture-provenance.json"


def inspect(root, inventory, names):
    if not 1 <= len(names) <= 64:
        raise ValueError("Select 1 to 64 fixture paths.")
    results = []
    for name in names:
        rel = PurePosixPath(name)
        if (name != rel.as_posix() or not name.startswith("fixtures/testing/")
                or ".." in rel.parts or "\\" in name or ":" in name):
            raise ValueError("Use a canonical fixtures/testing/ path.")
        expected = inventory.get(name)
        if expected is None:
            results.append({"path": name, "provenance": "unclassified"})
            continue
        path = root.joinpath(*rel.parts)
        try:
            current = root
            for index, part in enumerate(rel.parts):
                current = current / part
                info = current.lstat()
                mode = info.st_mode
                # Detect junctions even on Python 3.11, where is_junction is absent.
                attributes = getattr(info, "st_file_attributes", 0)
                linked = stat.S_ISLNK(mode) or bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
                ordinary = stat.S_ISREG(mode) if index == len(rel.parts) - 1 else stat.S_ISDIR(mode)
                if linked or not ordinary:
                    raise OSError("Fixture path is not an ordinary file under ordinary directories.")
            with path.open("rb") as stream:
                data = stream.read(1024 * 1024 + 1)
            verified = len(data) <= 1024 * 1024 and hashlib.sha256(data).hexdigest() in expected
        except OSError:
            verified = False
        results.append({"path": name, "provenance": "synthetic" if verified else "not-verified"})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="Repository-relative fixture paths")
    parser.add_argument("--json", action="store_true", help="Print JSON for a separate sidecar")
    args = parser.parse_args()
    try:
        inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
        results = inspect(ROOT, inventory["sha256_options"], args.paths)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    complete = all(row["provenance"] == "synthetic" for row in results)
    if args.json:
        print(json.dumps({"schema": 1, "inputs": results, "all_inputs_synthetic": complete,
                          "output_verified": False}, indent=2))
    else:
        print("SYNTHETIC INPUTS ONLY" if complete else "INPUT PROVENANCE NOT VERIFIED")
        print("Output provenance is not verified by this check.")
        for row in results:
            print(f'{row["provenance"]}: {row["path"]}')
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
