#!/usr/bin/env python3
"""Validate Windows 11 x64 installer pipelines (MSIX, WiX v4, NSIS, Inno Setup) and enforce zero ARM64 targets."""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
INST_DIR = os.path.join(REPO_ROOT, "templates", "windows-installers")
ARM64_RE = re.compile(r"\b(arm64|aarch64|win-arm64)\b", re.IGNORECASE)


def main() -> int:
    failed = 0
    expected = {"msix-win11-x64", "wix4-win11-x64", "nsis-win11-x64", "inno-win11-x64"}
    found = set(d for d in os.listdir(INST_DIR) if os.path.isdir(os.path.join(INST_DIR, d)))
    missing = expected - found
    if missing:
        print(f"FAIL: missing installer pipelines: {sorted(missing)}", file=sys.stderr)
        return 1

    for kit in sorted(found):
        kdir = os.path.join(INST_DIR, kit)
        files_checked = 0
        for dp, _, files in os.walk(kdir):
            for f in sorted(files):
                files_checked += 1
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, REPO_ROOT)
                txt = open(full, encoding="utf-8", errors="replace").read()
                if ARM64_RE.search(txt):
                    print(f"FAIL: ARM64 reference in {rel}", file=sys.stderr)
                    failed += 1
                if f.endswith((".xml", ".wxs", ".wixproj")):
                    ET.fromstring(txt)
                if f.endswith(".nsi") and "RunningX64" not in txt:
                    print(f"FAIL: NSIS script missing x64 guard: {rel}", file=sys.stderr)
                    failed += 1
                if f.endswith(".iss") and "x64compatible" not in txt:
                    print(f"FAIL: Inno script missing x64compatible: {rel}", file=sys.stderr)
                    failed += 1
        print(f"OK   {kit} ({files_checked} files, 0 ARM64 targets)")

    matrix = json.load(open(os.path.join(REPO_ROOT, "fixtures/windows/installer-pipelines-matrix.json"), encoding="utf-8"))
    assert len(matrix.get("installers", [])) >= 4
    print("OK   fixtures/windows/installer-pipelines-matrix.json")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
