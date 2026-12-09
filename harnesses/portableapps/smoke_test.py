#!/usr/bin/env python3
# DEPRECATED (2026-12-08): this harness uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.
#
"""Smoke test PortableApps.com templates and positive/negative fixtures."""
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
sys.path.insert(0, SCRIPT_DIR)
from paf_validator import validate_paf


def main() -> int:
    failed = 0
    for rel in ("templates/portableapps/full-paf-skeleton", "fixtures/portableapps/valid-paf"):
        res = validate_paf(os.path.join(REPO_ROOT, rel))
        if not res["ok"]:
            print(f"FAIL positive PAF {rel}: {res['errors']}", file=sys.stderr)
            failed += 1
        else:
            print(f"OK   positive PAF: {rel}")

    neg = validate_paf(os.path.join(REPO_ROOT, "fixtures/portableapps/invalid-paf"))
    if neg["ok"]:
        print("FAIL negative PAF fixture unexpectedly passed", file=sys.stderr)
        failed += 1
    else:
        print(f"OK   negative PAF rejected ({neg['errors'][0]})")

    spec = json.load(open(os.path.join(REPO_ROOT, "fixtures/portableapps/paf_spec_matrix.json"), encoding="utf-8"))
    assert spec.get("format_version") == "3.8"
    print("OK   fixtures/portableapps/paf_spec_matrix.json")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
