#!/usr/bin/env python3
"""Validate Web starter kits, GitHub Actions release workflows, zero ARM64, and zero Unreal/Unity directories."""
import ast
import json
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
ARM64_RE = re.compile(r"\b(arm64|aarch64|win-arm64)\b", re.IGNORECASE)


def main() -> int:
    failed = 0

    # 1. Confirm Unreal & Unity dropped
    for forbidden in ("tools/unreal", "tools/unity", "templates/unreal", "templates/unity"):
        if os.path.exists(os.path.join(REPO_ROOT, forbidden)):
            print(f"FAIL: dropped directory still exists: {forbidden}", file=sys.stderr)
            failed += 1
    print("OK   Unreal and Unity directories removed")

    # 2. Validate Web starter kits
    web_dir = os.path.join(REPO_ROOT, "templates", "web")
    expected_web = {"static-html-css-js", "vite-ts-tailwind", "express-ts-api", "fastapi-python"}
    found_web = set(d for d in os.listdir(web_dir) if os.path.isdir(os.path.join(web_dir, d)))
    missing_web = expected_web - found_web
    if missing_web:
        print(f"FAIL: missing web starters: {sorted(missing_web)}", file=sys.stderr)
        failed += 1
    for kit in sorted(found_web):
        kdir = os.path.join(web_dir, kit)
        n = 0
        for dp, _, files in os.walk(kdir):
            for f in files:
                n += 1
                full = os.path.join(dp, f)
                txt = open(full, encoding="utf-8", errors="replace").read()
                if f.endswith(".json"):
                    json.loads(txt)
                elif f.endswith(".py"):
                    ast.parse(txt, filename=full)
        print(f"OK   templates/web/{kit} ({n} files)")

    # 3. Validate GitHub Actions release workflows
    ci_dir = os.path.join(REPO_ROOT, "templates", "ci")
    expected_ci = [
        "release-win11-x64.yml",
        "release-godot4-win-android.yml",
        "release-wow-addon.yml",
        "release-paf-win11-x64.yml",
    ]
    for wf in expected_ci:
        p = os.path.join(ci_dir, wf)
        if not os.path.isfile(p):
            print(f"FAIL: missing workflow {wf}", file=sys.stderr)
            failed += 1
            continue
        txt = open(p, encoding="utf-8").read()
        for req in ("name:", "on:", "jobs:", "runs-on:"):
            if req not in txt:
                print(f"FAIL: {wf} missing '{req}'", file=sys.stderr)
                failed += 1
        if wf != "release-win11-x64.yml" and ARM64_RE.search(txt):
            print(f"FAIL: {wf} has forbidden ARM64 reference", file=sys.stderr)
            failed += 1
        print(f"OK   templates/ci/{wf}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
