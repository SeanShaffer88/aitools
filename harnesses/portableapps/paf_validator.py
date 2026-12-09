#!/usr/bin/env python3
# DEPRECATED (2026-12-08): this harness uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.
#
"""Validate PortableApps.com Format (PAF 3.8+) directory structure, appinfo.ini, installer.ini, and PAL Launcher INI."""
import argparse
import configparser
import json
import os
import re
import sys

REQUIRED_APPINFO = [
    ("Format", "Type"),
    ("Format", "Version"),
    ("Details", "Name"),
    ("Details", "AppID"),
    ("Details", "Publisher"),
    ("Details", "Category"),
    ("Version", "PackageVersion"),
    ("Version", "DisplayVersion"),
    ("Control", "Start"),
]
ARM64_RE = re.compile(r"\b(arm64|aarch64|win-arm64)\b", re.IGNORECASE)


def parse_ini(path: str) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None)
    cp.optionxform = str
    cp.read(path, encoding="utf-8")
    return cp


def validate_paf(root: str) -> dict:
    errors = []
    warnings = []
    root = os.path.abspath(root)

    for req_dir in ("App", "App/AppInfo", "Data"):
        if not os.path.isdir(os.path.join(root, req_dir)):
            errors.append(f"Missing required directory: {req_dir}")

    appinfo_path = os.path.join(root, "App", "AppInfo", "appinfo.ini")
    meta = {}
    if not os.path.isfile(appinfo_path):
        errors.append("Missing App/AppInfo/appinfo.ini")
    else:
        cp = parse_ini(appinfo_path)
        for sec, key in REQUIRED_APPINFO:
            val = cp.get(sec, key, fallback="").strip()
            if not val:
                errors.append(f"appinfo.ini missing/empty [{sec}] {key}")
            else:
                meta[f"{sec}.{key}"] = val
        pkg_ver = meta.get("Version.PackageVersion", "")
        if pkg_ver and not re.match(r"^\d+\.\d+\.\d+\.\d+$", pkg_ver):
            errors.append(f"PackageVersion must be 4-part numeric (got '{pkg_ver}')")

    launcher_dir = os.path.join(root, "App", "AppInfo", "Launcher")
    if os.path.isdir(launcher_dir):
        for name in sorted(os.listdir(launcher_dir)):
            if name.endswith(".ini"):
                lcp = parse_ini(os.path.join(launcher_dir, name))
                if not lcp.has_section("Launch"):
                    errors.append(f"Launcher/{name}: missing [Launch] section")
                elif not (lcp.get("Launch", "ProgramExecutable", fallback="").strip()
                          or lcp.get("Launch", "ProgramExecutable64", fallback="").strip()):
                    errors.append(f"Launcher/{name}: [Launch] needs ProgramExecutable or ProgramExecutable64")

    for dp, _, files in os.walk(root):
        for f in files:
            if f.endswith((".ini", ".nsi", ".nsh", ".ps1", ".sh")):
                txt = open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
                if ARM64_RE.search(txt):
                    errors.append(f"{os.path.relpath(os.path.join(dp, f), root)}: contains forbidden ARM64 reference")

    return {"dir": root, "ok": len(errors) == 0, "errors": errors, "warnings": warnings, "meta": meta}


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate a PortableApps.com Format (PAF) package directory.")
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    results = [validate_paf(d) for d in args.dirs]
    all_ok = all(r["ok"] for r in results)
    if args.json:
        print(json.dumps({"ok": all_ok, "results": results}, indent=2))
    else:
        for r in results:
            status = "OK" if r["ok"] else "FAIL"
            print(f"[{status}] {r['dir']} (AppID={r['meta'].get('Details.AppID', '?')}, v{r['meta'].get('Version.DisplayVersion', '?')})")
            for e in r["errors"]:
                print(f"  ERROR: {e}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
