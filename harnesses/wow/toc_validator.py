#!/usr/bin/env python3
"""Validate World of Warcraft .toc files, referenced files, and deprecated APIs."""
import argparse
import json
import os
import re
import sys

VALID_INTERFACE_RE = re.compile(r"^\d{5,6}(\s*,\s*\d{5,6})*$")
DEPRECATED_PATTERNS = [
    (re.compile(r"\bGetSpellInfo\s*\("), "GetSpellInfo removed in 11.0+; use C_Spell.GetSpellInfo"),
    (re.compile(r"\bGetContainerNumSlots\s*\("), "GetContainerNumSlots moved to C_Container.GetContainerNumSlots"),
    (re.compile(r"\bInterfaceOptions_AddCategory\s*\("), "InterfaceOptions_AddCategory replaced by Settings.RegisterCanvasLayoutCategory"),
]


def validate_toc(toc_path: str, strict_deprecated: bool = False) -> dict:
    errors = []
    warnings = []
    meta = {}
    files = []
    seen_files = set()

    if not os.path.isfile(toc_path):
        return {"toc": toc_path, "ok": False, "errors": [f"TOC not found: {toc_path}"], "warnings": [], "meta": {}, "files": []}

    addon_dir = os.path.dirname(os.path.abspath(toc_path))
    with open(toc_path, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    for idx, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("##"):
            body = line[2:].strip()
            if ":" not in body:
                warnings.append(f"Line {idx}: malformed metadata tag '{line}'")
                continue
            k, v = body.split(":", 1)
            meta[k.strip()] = v.strip()
        elif line.startswith("#"):
            continue
        else:
            norm = line.replace("\\", "/")
            if norm in seen_files:
                warnings.append(f"Line {idx}: duplicate file entry '{norm}'")
            seen_files.add(norm)
            files.append(norm)
            full = os.path.join(addon_dir, norm)
            if not os.path.isfile(full):
                errors.append(f"Line {idx}: referenced file missing: {norm}")

    if "Interface" not in meta:
        errors.append("Missing required ## Interface tag")
    elif not VALID_INTERFACE_RE.match(meta["Interface"]):
        errors.append(f"Invalid ## Interface value: '{meta['Interface']}'")

    if "Title" not in meta or not meta["Title"]:
        errors.append("Missing required ## Title tag")

    if not files:
        warnings.append("TOC lists no .lua or .xml files")

    for rel in files:
        if not rel.endswith(".lua"):
            continue
        full = os.path.join(addon_dir, rel)
        if not os.path.isfile(full):
            continue
        with open(full, encoding="utf-8", errors="replace") as lf:
            src = lf.read()
        for pat, msg in DEPRECATED_PATTERNS:
            if pat.search(src):
                if strict_deprecated:
                    errors.append(f"{rel}: {msg}")
                else:
                    warnings.append(f"{rel}: {msg}")

    return {
        "toc": toc_path,
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "meta": meta,
        "files": files,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate WoW .toc files and referenced Lua/XML files.")
    ap.add_argument("paths", nargs="+", help="Path(s) to .toc files or addon directories")
    ap.add_argument("--json", action="store_true", help="Output JSON report")
    ap.add_argument("--strict-deprecated", action="store_true", help="Treat deprecated API usage as errors")
    args = ap.parse_args()

    tocs = []
    for p in args.paths:
        if os.path.isdir(p):
            for name in sorted(os.listdir(p)):
                if name.endswith(".toc"):
                    tocs.append(os.path.join(p, name))
        else:
            tocs.append(p)

    if not tocs:
        print("No .toc files found", file=sys.stderr)
        return 2

    results = [validate_toc(t, strict_deprecated=args.strict_deprecated) for t in tocs]
    all_ok = all(r["ok"] for r in results)

    if args.json:
        print(json.dumps({"ok": all_ok, "results": results}, indent=2))
    else:
        for r in results:
            status = "OK" if r["ok"] else "FAIL"
            print(f"[{status}] {r['toc']} (Interface={r['meta'].get('Interface', '?')}, files={len(r['files'])})")
            for e in r["errors"]:
                print(f"  ERROR: {e}")
            for w in r["warnings"]:
                print(f"  WARN:  {w}")

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
