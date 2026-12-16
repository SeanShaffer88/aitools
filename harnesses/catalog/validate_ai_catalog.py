#!/usr/bin/env python3
"""Check the generated resource catalog and tool manifest against repository files."""
import json
import os
import re
import runpy
from pathlib import Path
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST_PATH = os.path.join(ROOT, "tools", "manifest.json")
CATALOG_PATH = os.path.join(ROOT, "docs", "AI-CATALOG.json")
INVENTORY_ROOTS = ("docs", "templates", "harnesses", "fixtures", "tutorials", "vendor")


def collect_tools() -> set[str]:
    paths = set()
    for base, _, files in os.walk(os.path.join(ROOT, "tools")):
        for name in files:
            if os.path.splitext(name)[1] in {".ps1", ".sh", ".py"}:
                paths.add(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/"))
    return paths


def collect_inventory_files(base: str) -> set[str]:
    output = subprocess.check_output(
        ["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard", "--", base],
        text=True,
    )
    paths = {
        line.strip().replace(os.sep, "/")
        for line in output.splitlines()
        if line.strip() and os.path.isfile(os.path.join(ROOT, line.strip()))
    }
    if base == "docs":
        paths.discard("docs/AI-CATALOG.json")
    return paths


def check_markdown_links() -> list[str]:
    errors = []
    pattern = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
    for dirpath, _, filenames in os.walk(ROOT):
        if ".git" in dirpath.split(os.sep):
            continue
        rel_dir = os.path.relpath(dirpath, ROOT).replace(os.sep, "/")
        # Vendored upstream READMEs may retain links to source files intentionally
        # omitted from the vendored subset; validate first-party documentation.
        if rel_dir == "vendor" or rel_dir.startswith("vendor/"):
            continue
        for filename in filenames:
            if not filename.lower().endswith(".md"):
                continue
            full = os.path.join(dirpath, filename)
            text = open(full, encoding="utf-8", errors="replace").read()
            for target in pattern.findall(text):
                target = target.strip().split()[0].strip("<>")
                if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                target = target.split("#", 1)[0]
                if not target:
                    continue
                candidate = os.path.normpath(os.path.join(dirpath, target))
                if not os.path.exists(candidate):
                    errors.append(f"{os.path.relpath(full, ROOT)}: broken link target {target}")
    return errors


def main() -> int:
    errors = []
    manifest = json.load(open(MANIFEST_PATH, encoding="utf-8"))
    listed_tools = [item["path"] for item in manifest.get("tools", [])]
    if len(listed_tools) != len(set(listed_tools)):
        errors.append("tools/manifest.json contains duplicate tool paths")
    actual_tools = collect_tools()
    if set(listed_tools) != actual_tools:
        missing = sorted(actual_tools - set(listed_tools))
        stale = sorted(set(listed_tools) - actual_tools)
        if missing:
            errors.append(f"manifest missing tools: {missing[:5]}")
        if stale:
            errors.append(f"manifest has stale tools: {stale[:5]}")

    try:
        generator = runpy.run_path(os.path.join(ROOT, "tools", "utils", "generate-manifest.py"))
        expected = generator["scan"]()
        actual = manifest.get("tools", [])
        if actual != expected:
            errors.append("tool manifest is not current; regenerate the tool catalogs")
        compact = json.loads(Path(ROOT, "docs", "AI-CATALOG.min.json").read_text(encoding="utf-8"))
        if compact != generator["compact_catalog"](expected):
            errors.append("compact tool catalog is not current; regenerate the tool catalogs")
    except (OSError, ValueError) as error:
        errors.append(f"cannot validate tool metadata/catalogs: {error}")

    catalog = json.load(open(CATALOG_PATH, encoding="utf-8"))
    if catalog.get("catalog_version") != 1:
        errors.append("unsupported AI catalog version")
    for entry in catalog.get("entry_points", []):
        if not os.path.exists(os.path.join(ROOT, entry["path"])):
            errors.append(f"catalog entry point missing: {entry['path']}")

    inventory = catalog.get("file_inventory", {})
    for base in INVENTORY_ROOTS:
        listed = inventory.get(base, [])
        paths = [item["path"] for item in listed]
        if len(paths) != len(set(paths)):
            errors.append(f"catalog has duplicate inventory paths under {base}")
        actual = collect_inventory_files(base)
        if set(paths) != actual:
            absent = sorted(actual - set(paths))
            stale = sorted(set(paths) - actual)
            if absent:
                errors.append(f"catalog missing {base} paths: {absent[:5]}")
            if stale:
                errors.append(f"catalog has stale {base} paths: {stale[:5]}")
    domain_ids = [domain["id"] for domain in catalog.get("domain_map", [])]
    if len(domain_ids) != len(set(domain_ids)):
        errors.append("AI catalog contains duplicate domain ids")
    for domain in catalog.get("domain_map", []):
        for key, prefix in (("tools", "tools"), ("templates", "templates"),
                            ("harnesses", "harnesses"), ("fixtures", "fixtures"),
                            ("tutorials", "tutorials")):
            for name in domain.get(key, []):
                if name == ".":
                    continue
                if not os.path.isdir(os.path.join(ROOT, prefix, name)):
                    errors.append(f"domain {domain['id']} maps missing {prefix}/{name}")

    errors.extend(check_markdown_links())
    if errors:
        for error in errors:
            print(f"FAIL {error}", file=sys.stderr)
        return 1
    print(f"OK   AI catalog: {len(domain_ids)} domains, {len(listed_tools)} tools, all indexed files exist")
    print("OK   Markdown links resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
