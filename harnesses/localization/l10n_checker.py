#!/usr/bin/env python3
"""Validate locale JSON catalogs against a base locale (missing/extra keys, placeholder mismatch, empty values)."""
import argparse
import json
import re
import sys

PLACEHOLDER_RE = re.compile(r"(\{[A-Za-z0-9_]+\}|%[sdif])")


def placeholders(s: str) -> list[str]:
    return sorted(PLACEHOLDER_RE.findall(s))


def check_locale(base: dict, target: dict, name: str) -> list[str]:
    errs = []
    for k, bv in base.items():
        if k not in target:
            errs.append(f"{name}: missing key '{k}'")
            continue
        tv = target[k]
        if not isinstance(tv, str) or not tv.strip():
            errs.append(f"{name}: empty/non-string value for '{k}'")
            continue
        if isinstance(bv, str) and placeholders(bv) != placeholders(tv):
            errs.append(f"{name}: placeholder mismatch for '{k}' (expected {placeholders(bv)}, got {placeholders(tv)})")
    for k in target:
        if k not in base:
            errs.append(f"{name}: extra key '{k}'")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate locale JSON files against a base locale.")
    ap.add_argument("--base", required=True)
    ap.add_argument("locales", nargs="+")
    args = ap.parse_args()

    base = json.load(open(args.base, encoding="utf-8"))
    all_errs = []
    for loc in args.locales:
        data = json.load(open(loc, encoding="utf-8"))
        errs = check_locale(base, data, loc)
        if errs:
            all_errs.extend(errs)
        else:
            print(f"OK   locale {loc} ({len(data)} keys)")
    for e in all_errs:
        print(f"FAIL {e}", file=sys.stderr)
    return 0 if not all_errs else 1


if __name__ == "__main__":
    sys.exit(main())
