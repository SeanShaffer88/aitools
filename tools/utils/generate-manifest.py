#!/usr/bin/env python3
"""Generate tools/manifest.json — a machine-readable index of every tool.

Scans tools/ for *.ps1, *.sh, *.py and records path, category, kind, and
whether the file advertises --help / -WhatIf / --dry-run support.
Run: python3 tools/utils/generate-manifest.py
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools")
OUT = os.path.join(TOOLS, "manifest.json")

COMPACT = Path(ROOT, "docs", "AI-CATALOG.min.json")
METADATA = Path(TOOLS, "tool-metadata.json")
COLUMNS = ["path", "category", "summary", "platforms", "requires"]
PLATFORMS = {"windows", "linux", "macos"}


def read_metadata(path, known_paths):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate metadata key: {key}")
            result[key] = value
        return result

    rows = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_pairs)
    if not isinstance(rows, dict):
        raise ValueError("tool metadata must be a mapping")
    for key, row in rows.items():
        if key not in known_paths:
            raise ValueError(f"unknown tool metadata path: {key}")
        if not isinstance(row, dict) or set(row) != {"summary", "platforms", "requires"}:
            raise ValueError(f"invalid metadata fields for {key}")
        summary = row["summary"]
        if not isinstance(summary, str) or not summary.strip() or len(summary) > 120 or any(
            ord(c) < 32 for c in summary
        ):
            raise ValueError(f"invalid summary for {key}")
        for field in ("platforms", "requires"):
            items = row[field]
            if items is None:
                continue
            if not isinstance(items, list) or any(
                not isinstance(i, str) or not i.strip() or len(i) > 100 or any(ord(c) < 32 for c in i)
                for i in items
            ) or len(set(items)) != len(items):
                raise ValueError(f"invalid {field} for {key}")
            if field == "platforms" and (not items or set(items) - PLATFORMS):
                raise ValueError(f"invalid platforms for {key}")
    return rows


def compact_catalog(entries):
    return {
        "schema": 1,
        "note": "Null means not reviewed or unknown. A platform lists a reviewed route, not all compatible systems.",
        "columns": COLUMNS,
        "tools": [[entry[column] for column in COLUMNS] for entry in entries],
    }


KINDS = {".ps1": "powershell", ".sh": "bash", ".py": "python"}


def scan():
    entries = []
    for dirpath, _, files in os.walk(TOOLS):
        for name in sorted(files):
            ext = os.path.splitext(name)[1]
            if ext not in KINDS:
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            category = os.path.relpath(dirpath, TOOLS).split(os.sep)[0]
            # Report repository text size independently of checkout line endings.
            with open(full, "rb") as f:
                content = f.read().replace(b"\r\n", b"\n")
            text = content.decode("utf-8", errors="replace")
            entries.append({
                "path": rel,
                "category": category,
                "kind": KINDS[ext],
                "help": bool(re.search(r"--help|-h\b|HelpMessage", text)),
                "dry_run": bool(re.search(r"--dry-run|-WhatIf|ShouldProcess", text)),
                "size_bytes": len(content),
            })
    entries.sort(key=lambda e: e["path"])
    metadata = read_metadata(METADATA, {entry["path"] for entry in entries})
    for entry in entries:
        entry.update(metadata.get(entry["path"], {"summary": None, "platforms": None, "requires": None}))
    return entries


def main() -> int:
    try:
        tools = scan()
    except (OSError, ValueError) as exc:
        print(f"Cannot generate tool catalogs: {exc}", file=sys.stderr)
        return 2
    manifest = {
        "repo": "aitools",
        "description": "Exhaustive toolbox of actual files: scripts, templates, vendored libraries, assets. Reference/info library lives in the separate DevTools repo.",
        "conventions": {
            "exit_codes": {"0": "success", "1": "runtime failure", "2": "usage error"},
            "dry_run": "mutating tools support -WhatIf (ps1) or --dry-run (sh)",
            "help": "every tool supports --help or Get-Help",
            "self_hosted": "all content is stored in this repo; external-only binaries are listed in docs/RESOURCES.md",
        },
        "entry_points": {
            "readme": "README.md",
            "llms_txt": "llms.txt",
            "ai_index": "docs/AI-INDEX.md",
            "ai_catalog_compact": "docs/AI-CATALOG.min.json",
            "ai_catalog": "docs/AI-CATALOG.json",
            "agent_guide": "docs/AGENT_GUIDE.md",
            "agents_md": "AGENTS.md",
            "prerequisites": "docs/PREREQUISITES.md",
            "resources_policy": "docs/RESOURCES.md",
            "templates": "templates/README.md",
            "vendor": "vendor/README.md",
        },
        "tools": tools,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    compact = compact_catalog(tools)
    # Keep rows short and directly searchable in line-oriented readers.
    header = json.dumps({k: v for k, v in compact.items() if k != "tools"}, ensure_ascii=False)
    rows = ",\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in compact["tools"])
    COMPACT.write_text(header[:-1] + ', "tools": [\n' + rows + "\n]}\n", encoding="utf-8", newline="\n")
    print(f"Wrote {COMPACT} with {len(tools)} tools")
    print(f"Wrote {OUT} with {len(tools)} tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())
