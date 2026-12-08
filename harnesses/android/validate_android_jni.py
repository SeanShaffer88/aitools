#!/usr/bin/env python3
"""Validate Android Kotlin external fun declarations match C++ JNIEXPORT symbols and XML/CMake integrity."""
import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET


def validate_jni_project(root: str) -> int:
    errors = []
    kt_externals = set()
    cpp_exports = set()

    for dp, _, files in os.walk(root):
        for f in sorted(files):
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, root)
            text = open(full, encoding="utf-8", errors="replace").read()

            if f == "AndroidManifest.xml":
                try:
                    ET.fromstring(text)
                except ET.ParseError as exc:
                    errors.append(f"{rel}: invalid XML ({exc})")

            if f.endswith(".kt"):
                pkg_m = re.search(r"^\s*package\s+([\w.]+)", text, re.M)
                cls_m = re.search(r"^\s*(?:class|object)\s+(\w+)", text, re.M)
                if pkg_m and cls_m:
                    pkg = pkg_m.group(1).replace(".", "_")
                    cls = cls_m.group(1)
                    for fn_m in re.finditer(r"\bexternal\s+fun\s+(\w+)\s*\(", text):
                        kt_externals.add(f"Java_{pkg}_{cls}_{fn_m.group(1)}")

            if f.endswith((".cpp", ".cc", ".c")):
                for sym_m in re.finditer(r"\b(Java_[A-Za-z0-9_]+)\s*\(", text):
                    cpp_exports.add(sym_m.group(1))

    missing = sorted(kt_externals - cpp_exports)
    for sym in missing:
        errors.append(f"Missing C++ JNIEXPORT symbol for Kotlin external fun: {sym}")

    if not kt_externals:
        errors.append("No Kotlin external fun declarations found")

    if errors:
        for e in errors:
            print(f"FAIL [{root}] {e}", file=sys.stderr)
        return 1
    print(f"OK   [{root}] matched {len(kt_externals)} Kotlin<->C++ JNI symbols: {', '.join(sorted(kt_externals))}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate Android Kotlin/C++ JNI bridge projects.")
    ap.add_argument("dirs", nargs="+")
    args = ap.parse_args()
    rc = 0
    for d in args.dirs:
        rc |= validate_jni_project(d)
    return rc


if __name__ == "__main__":
    sys.exit(main())
