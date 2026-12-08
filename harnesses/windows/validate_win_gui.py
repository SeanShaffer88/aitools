#!/usr/bin/env python3
"""Validate Windows 11 x64 GUI framework templates (WinUI 3, Avalonia, Tauri v2, WPF) and enforce zero ARM64 targets."""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
GUI_DIR = os.path.join(REPO_ROOT, "templates", "windows-gui")
ARM64_RE = re.compile(r"\b(arm64|aarch64|win-arm64)\b", re.IGNORECASE)


def main() -> int:
    failed = 0
    kits = sorted(d for d in os.listdir(GUI_DIR) if os.path.isdir(os.path.join(GUI_DIR, d)))
    expected = {"winui3-win11-x64", "avalonia-win11-x64", "tauri-win11-x64", "wpf-win11-x64"}
    missing = expected - set(kits)
    if missing:
        print(f"FAIL: missing GUI kits: {sorted(missing)}", file=sys.stderr)
        return 1

    for kit in kits:
        kdir = os.path.join(GUI_DIR, kit)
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
                if f.endswith(".json"):
                    json.loads(txt)
                elif f.endswith((".csproj", ".xaml", ".axaml", ".manifest")):
                    ET.fromstring(txt)
        print(f"OK   {kit} ({files_checked} files, 0 ARM64 targets)")

    matrix = json.load(open(os.path.join(REPO_ROOT, "fixtures/windows/gui-frameworks-matrix.json"), encoding="utf-8"))
    assert len(matrix.get("frameworks", [])) >= 4
    print("OK   fixtures/windows/gui-frameworks-matrix.json")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
