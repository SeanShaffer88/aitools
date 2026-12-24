#!/usr/bin/env python3
"""Validate World of Warcraft .toc files, referenced files, and deprecated APIs."""
import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toc_audit import (audit_main, ref_path, text_regular, local_root, checked,
                       GateError, UnsafePath, MAX_TOC, MAX_SOURCE, MAX_LOADS, MAX_TOTAL)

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

    try:
        addon_dir = local_root(os.path.dirname(os.path.abspath(toc_path)))
        toc_name = os.path.basename(toc_path)
        lines = text_regular(addon_dir, toc_name, MAX_TOC, strict=False).splitlines()
    except FileNotFoundError:
        return {"toc": toc_path, "ok": False, "errors": [f"TOC not found: {toc_path}"], "warnings": [], "meta": {}, "files": []}
    except (OSError, UnsafePath, GateError, ValueError):
        return {"toc": toc_path, "ok": False, "errors": ["Unsafe or unreadable TOC refused."], "warnings": [], "meta": {}, "files": []}

    safe_files = []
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
            if len(files) >= MAX_LOADS:
                errors.append("TOC load entry limit exceeded.")
                break
            norm = line.replace("\\", "/")
            if norm in seen_files:
                warnings.append(f"Line {idx}: duplicate file entry '{norm}'")
            seen_files.add(norm)
            files.append(norm)
            try:
                safe = ref_path("", norm)
                checked(addon_dir, safe)
                safe_files.append((norm, safe))
            except FileNotFoundError:
                errors.append(f"Line {idx}: referenced file missing: {norm}")
            except (OSError, UnsafePath, GateError, ValueError):
                errors.append(f"Line {idx}: unsafe or unreadable file reference refused")

    if "Interface" not in meta:
        errors.append("Missing required ## Interface tag")
    elif not VALID_INTERFACE_RE.match(meta["Interface"]):
        errors.append(f"Invalid ## Interface value: '{meta['Interface']}'")

    if "Title" not in meta or not meta["Title"]:
        errors.append("Missing required ## Title tag")

    if not files:
        warnings.append("TOC lists no .lua or .xml files")

    source_bytes = 0
    for rel, safe in safe_files:
        if not rel.endswith(".lua"):
            continue
        try:
            src = text_regular(addon_dir, safe, MAX_SOURCE, strict=False)
            source_bytes += len(src.encode("utf-8"))
            if source_bytes > MAX_TOTAL:
                errors.append("Lua source read budget exceeded.")
                break
        except (OSError, UnsafePath, GateError, ValueError):
            errors.append("Unsafe or unreadable Lua input refused.")
            continue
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
    if "--audit" in sys.argv[1:]:
        return audit_main([arg for arg in sys.argv[1:] if arg != "--audit"])
    ap = argparse.ArgumentParser(description="Validate WoW .toc files and referenced Lua/XML files. Use --audit --help for the bounded profile audit.")
    ap.add_argument("paths", nargs="+", help="Path(s) to .toc files or addon directories")
    ap.add_argument("--json", action="store_true", help="Output JSON report")
    ap.add_argument("--strict-deprecated", action="store_true", help="Treat deprecated API usage as errors")
    args = ap.parse_args()

    tocs = []
    for p in args.paths:
        try:
            directory = local_root(p)
        except (OSError, UnsafePath, ValueError):
            tocs.append(p)
            continue
        # Only enumerate a verified ordinary local directory. Preserve sorted
        # legacy TOC selection and fail closed rather than follow directory links.
        names = []
        for index, entry in enumerate(directory.iterdir()):
            if index >= 10000:
                print("Directory scan limit exceeded", file=sys.stderr)
                return 2
            if entry.name.endswith(".toc"):
                names.append(entry.name)
        tocs.extend(os.path.join(p, name) for name in sorted(names))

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
