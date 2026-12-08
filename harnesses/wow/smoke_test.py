#!/usr/bin/env python3
"""Smoke test all WoW templates, tutorials, fixtures, and vendored TOCs."""
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
sys.path.insert(0, SCRIPT_DIR)

from toc_validator import validate_toc


def main() -> int:
    failed = 0

    for base in ("templates/wow", "tutorials/wow"):
        root = os.path.join(REPO_ROOT, base)
        for dirpath, _, files in os.walk(root):
            for f in sorted(files):
                if f.endswith(".toc"):
                    res = validate_toc(os.path.join(dirpath, f))
                    if not res["ok"]:
                        print(f"FAIL template/tutorial TOC: {res['toc']} -> {res['errors']}", file=sys.stderr)
                        failed += 1
                    else:
                        print(f"OK   {os.path.relpath(res['toc'], REPO_ROOT)}")

    neg_dir = os.path.join(REPO_ROOT, "fixtures/wow/toc")
    for name in ("invalid_missing_file.toc", "invalid_bad_interface.toc"):
        res = validate_toc(os.path.join(neg_dir, name))
        if res["ok"]:
            print(f"FAIL negative fixture unexpectedly passed: {name}", file=sys.stderr)
            failed += 1
        else:
            print(f"OK   negative fixture rejected: {name} ({res['errors'][0]})")

    for rel in (
        "fixtures/wow/combatlog/sample_cleu_events.json",
        "fixtures/wow/api-catalog/interface_versions.json",
    ):
        with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fh:
            data = json.load(fh)
        assert data, f"Empty JSON fixture: {rel}"
        print(f"OK   JSON fixture: {rel}")

    if failed:
        print(f"WoW smoke tests failed: {failed}", file=sys.stderr)
        return 1
    print("All WoW smoke tests passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
