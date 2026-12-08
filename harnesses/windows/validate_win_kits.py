#!/usr/bin/env python3
"""Validate all Windows 11 x64 language templates and enforce zero ARM64 targets."""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
TEMPLATES_DIR = os.path.join(REPO_ROOT, "templates", "windows-langs")
ARM64_RE = re.compile(r"\b(arm64|aarch64|win-arm64)\b", re.IGNORECASE)


def main() -> int:
    failed = 0
    langs = sorted(d for d in os.listdir(TEMPLATES_DIR) if os.path.isdir(os.path.join(TEMPLATES_DIR, d)))
    if len(langs) < 10:
        print(f"FAIL: expected at least 10 language kits, found {len(langs)}", file=sys.stderr)
        return 1

    for lang in langs:
        ldir = os.path.join(TEMPLATES_DIR, lang)
        file_count = 0
        for dp, _, files in os.walk(ldir):
            for f in sorted(files):
                file_count += 1
                full = os.path.join(dp, f)
                rel = os.path.relpath(full, REPO_ROOT)
                text = open(full, encoding="utf-8", errors="replace").read()
                if ARM64_RE.search(text):
                    print(f"FAIL: ARM64 reference found in {rel}", file=sys.stderr)
                    failed += 1
                if f.endswith(".json"):
                    json.loads(text)
                elif f.endswith((".csproj", ".fsproj", ".manifest", ".wxs")):
                    ET.fromstring(text)
        if file_count < 2:
            print(f"FAIL: {lang} has too few files ({file_count})", file=sys.stderr)
            failed += 1
        else:
            print(f"OK   {lang} ({file_count} files, 0 ARM64 targets)")

    # Validate fixtures/windows
    for rel in (
        "fixtures/windows/cli-contracts/sample_contract.json",
        "fixtures/windows/env/win11-x64-toolchain-matrix.json",
    ):
        data = json.load(open(os.path.join(REPO_ROOT, rel), encoding="utf-8"))
        assert data
        print(f"OK   fixture {rel}")

    for rel in (
        "fixtures/windows/manifests/win11-dpi-aware.manifest",
        "fixtures/windows/msi/product.wxs",
    ):
        ET.parse(os.path.join(REPO_ROOT, rel))
        print(f"OK   XML fixture {rel}")

    if failed:
        return 1
    print(f"Validated {len(langs)} Windows 11 x64 language kits cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
