#!/usr/bin/env python3
"""Validate Stylus UserCSS metadata headers and brace balance."""
import re
import sys

REQUIRED_META = ("@name", "@namespace", "@version")


def check_file(path: str) -> list[str]:
    txt = open(path, encoding="utf-8").read()
    errs = []
    m = re.search(r"/\*\s*==UserStyle==(.*?)==/UserStyle==\s*\*/", txt, re.S)
    if not m:
        errs.append(f"{path}: missing ==UserStyle== metadata block")
    else:
        meta = m.group(1)
        for req in REQUIRED_META:
            if req not in meta:
                errs.append(f"{path}: missing {req}")
    if txt.count("{") != txt.count("}"):
        errs.append(f"{path}: unbalanced braces ({{={txt.count('{')}, }}={txt.count('}')})")
    return errs


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: validate_userstyle.py <file.user.css...>", file=sys.stderr)
        return 2
    all_errs = []
    for p in sys.argv[1:]:
        errs = check_file(p)
        if errs:
            all_errs.extend(errs)
        else:
            print(f"OK   userstyle {p}")
    for e in all_errs:
        print(f"FAIL {e}", file=sys.stderr)
    return 0 if not all_errs else 1


if __name__ == "__main__":
    sys.exit(main())
