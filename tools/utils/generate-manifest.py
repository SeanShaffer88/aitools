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

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools")
OUT = os.path.join(TOOLS, "manifest.json")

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
    return entries


def main() -> int:
    tools = scan()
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
    print(f"Wrote {OUT} with {len(tools)} tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())
