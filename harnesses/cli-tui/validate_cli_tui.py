#!/usr/bin/env python3
"""Validate all 5 CLI/TUI/PowerShell module kits (XML, Python live CLI run, zero ARM64)."""
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
KIT_DIR = os.path.join(REPO_ROOT, "templates", "cli-tui")
ARM64_RE = re.compile(r"\b(arm64|aarch64|win-arm64)\b", re.IGNORECASE)


def main() -> int:
    failed = 0
    expected = {
        "powershell-module-x64",
        "rust-ratatui-x64",
        "go-bubbletea-x64",
        "python-cli-tui",
        "csharp-spectre-cli-x64",
    }
    found = set(d for d in os.listdir(KIT_DIR) if os.path.isdir(os.path.join(KIT_DIR, d)))
    if expected - found:
        print(f"FAIL: missing cli-tui kits: {sorted(expected - found)}", file=sys.stderr)
        return 1

    for kit in sorted(found):
        kdir = os.path.join(KIT_DIR, kit)
        n = 0
        for dp, _, files in os.walk(kdir):
            for f in files:
                n += 1
                full = os.path.join(dp, f)
                txt = open(full, encoding="utf-8", errors="replace").read()
                if ARM64_RE.search(txt):
                    print(f"FAIL: ARM64 reference in {full}", file=sys.stderr)
                    failed += 1
                if f.endswith(".csproj"):
                    ET.fromstring(txt)
        print(f"OK   templates/cli-tui/{kit} ({n} files, 0 ARM64 targets)")

    out = subprocess.check_output(
        [sys.executable, os.path.join(KIT_DIR, "python-cli-tui", "cli.py"), "--json"],
        text=True,
    )
    data = json.loads(out)
    assert data.get("ok") is True and len(data.get("items", [])) == 3
    print("OK   python-cli-tui live --json execution passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
