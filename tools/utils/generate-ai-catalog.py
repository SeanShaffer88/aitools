#!/usr/bin/env python3
"""Generate docs/AI-CATALOG.json from the repository's actual files.

Run: python3 tools/utils/generate-ai-catalog.py
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "AI-CATALOG.json")

DOMAINS = [
    {
        "id": "windows-desktop",
        "summary": "Windows 11 x64 development: 12 language kits, WinUI 3/Avalonia/Tauri/WPF, MSIX/WiX/NSIS/Inno installers, services, CLI/TUI, packaging.",
        "tools": ["windows"],
        "templates": ["windows-langs", "windows-gui", "windows-installers", "windows-services", "cli-tui"],
        "harnesses": ["windows", "cli-tui"],
        "fixtures": ["windows"],
        "tutorials": ["windows", "cli-tui"],
        "docs": ["WINDOWS-DEV.md", "PREREQUISITES.md", "TROUBLESHOOTING.md"],
        "search_terms": ["Windows 11", "x64", "WinUI 3", "Avalonia", "Tauri", "WPF", "MSIX", "WiX", "NSIS", "Inno Setup", "PowerShell", "installer", "service", "tray"],
    },
    {
        "id": "godot-android-game-development",
        "summary": "Godot 4 game development and Android Kotlin/C++20 JNI: starters, shaders, GDExtension, audio, physics, exports, NDK.",
        "tools": ["godot", "android-ndk"],
        "templates": ["godot", "android-kotlin-cpp", "android", "cmake", "kotlin"],
        "harnesses": ["godot", "android"],
        "fixtures": ["godot", "android"],
        "tutorials": ["godot-android"],
        "docs": ["ENGINES.md", "GAMEGATE.md", "KOTLIN-CPP.md", "RELEASING.md", "WORKFLOWS.md", "PROFILING.md", "TESTING.md"],
        "search_terms": ["Godot 4", "Android", "Kotlin", "C++20", "JNI", "GDExtension", "shader", "audio", "physics", "NDK", "APK", "AAB"],
    },
    {
        "id": "world-of-warcraft-addons",
        "summary": "WoW Retail and Classic addon authoring, UI, SavedVariables, minimap buttons, Ace3-style modules, TOC validation, tests, packaging.",
        "tools": ["wow"],
        "templates": ["wow"],
        "harnesses": ["wow"],
        "fixtures": ["wow"],
        "tutorials": ["wow"],
        "docs": ["WOW-ADDONS.md"],
        "search_terms": ["World of Warcraft", "WoW", "addon", "Lua", "TOC", "SavedVariables", "LibDBIcon", "minimap", "Ace3", "Retail", "Classic"],
    },
    {
        "id": "web-and-docker",
        "summary": "Static HTML/CSS/JS, Vite/TypeScript/Tailwind, Express API, FastAPI, Docker/Compose (linux/amd64), release workflows.",
        "tools": ["web", "ci"],
        "templates": ["web", "ci"],
        "harnesses": ["web"],
        "fixtures": [],
        "tutorials": ["web"],
        "docs": ["WEB-USERSTYLES.md", "WORKFLOWS.md", "SECURITY.md"],
        "search_terms": ["web", "HTML", "CSS", "JavaScript", "TypeScript", "Vite", "Tailwind", "Express", "FastAPI", "Docker", "Compose", "Postgres", "Redis"],
    },
    {
        "id": "embedded-databases",
        "summary": "SQLite WAL mode, migrations, CRUD, inspection and online backups across Python, C++20, Rust and Android Kotlin.",
        "tools": ["database"],
        "templates": ["database"],
        "harnesses": ["database"],
        "fixtures": [],
        "tutorials": ["database"],
        "docs": ["SAVE-GAMES.md", "KOTLIN-CPP.md"],
        "search_terms": ["SQLite", "database", "WAL", "migration", "backup", "CRUD", "Python", "C++", "Rust", "Kotlin"],
    },
    {
        "id": "cli-tui-and-powershell-modules",
        "summary": "CLI/TUI starters in Rust Ratatui, Go Bubble Tea, Python and C# Spectre.Console; PowerShell 7 modules and Pester.",
        "tools": ["cli-tui"],
        "templates": ["cli-tui"],
        "harnesses": ["cli-tui"],
        "fixtures": [],
        "tutorials": ["cli-tui"],
        "docs": ["WINDOWS-DEV.md", "PYTHON.md", "KOTLIN-CPP.md"],
        "search_terms": ["CLI", "TUI", "terminal", "Ratatui", "Bubble Tea", "Spectre.Console", "PowerShell module", "Pester"],
    },
    {
        "id": "asset-pipeline",
        "summary": "Batch image, audio, sprite-sheet and video processing, optimization, metadata removal and asset validation.",
        "tools": ["asset-pipeline"],
        "templates": [],
        "harnesses": ["asset-pipeline"],
        "fixtures": [],
        "tutorials": [],
        "docs": ["WORKFLOWS.md", "PREREQUISITES.md", "TROUBLESHOOTING.md"],
        "search_terms": ["asset", "image", "audio", "video", "spritesheet", "resize", "optimize", "metadata", "FFmpeg", "ImageMagick", "glTF", "GLB"],
    },
    {
        "id": "core-language-utilities",
        "summary": "C++20 host tooling, Kotlin project/game utilities, Python tooling, and original zero-dependency C++/Python libraries.",
        "tools": ["cpp", "kotlin", "python", "utils"],
        "templates": ["cpp", "kotlin", "python"],
        "harnesses": ["orig-libs"],
        "fixtures": [],
        "tutorials": ["core-utilities"],
        "docs": ["KOTLIN-CPP.md", "PYTHON.md"],
        "search_terms": ["C++20", "Kotlin", "Python", "game loop", "object pool", "event bus", "SPSC ring", "WAV", "INI", "ECS", "FSM", "retry"],
    },
    {
        "id": "localization-and-save-data",
        "summary": "Localization and placeholder validation, local STE drafting, and versioned JSON save migrations and backups.",
        "tools": ["localization", "save-game", "writing"],
        "templates": ["localization", "save"],
        "harnesses": ["localization", "save-game", "writing"],
        "fixtures": ["localization", "save", "writing"],
        "tutorials": ["core-utilities"],
        "docs": ["LOCALIZATION.md", "SAVE-GAMES.md", "STE-DRAFTING.md"],
        "search_terms": ["localization", "l10n", "translation", "locale", "placeholder", "save game", "migration", "checksum", "backup", "ASD-STE100", "Simplified Technical English", "draft wording"],
    },
    {
        "id": "testing-profiling-and-publishing",
        "summary": "Cross-repo tests, golden snapshots, JSON edge-case fuzzing, latency/memory profiling, changelogs, stable update checks and release bundle verification.",
        "tools": ["testing", "profiling", "publishing"],
        "templates": [],
        "harnesses": ["testing", "profiling", "publishing"],
        "fixtures": ["publishing", "testing"],
        "tutorials": ["core-utilities"],
        "docs": ["FILETYPE-TEST-PACK.md", "TOOLBOX-STATUS-REPLAY.md", "TOOLBOX-CHECK-PLAN.md", "TESTING.md", "SOFTGATE.md", "OPSFORGE.md", "AGENT-HANDOFF.md", "PROFILING.md", "PUBLISHING.md", "RELEASING.md"],
        "search_terms": ["test", "golden", "snapshot", "fuzz", "benchmark", "p95", "memory", "changelog", "release", "checksum", "update check", "SemVer"],
    },
    {
        "id": "portableapps",
        "summary": "PortableApps.com Format 3.8 package structure, launcher INI, validators, fixtures and x64 packaging.",
        "tools": ["portableapps"],
        "templates": ["portableapps"],
        "harnesses": ["portableapps"],
        "fixtures": ["portableapps"],
        "tutorials": ["portableapps"],
        "docs": ["PORTABLEAPPS.md", "PAF-SOURCE-DELIVERY.md"],
        "search_terms": ["PortableApps", "PAF", "launcher", "portable", "Windows x64"],
    },
    {
        "id": "userstyles",
        "summary": "Stylus UserCSS starter styles and metadata/structure validation.",
        "tools": ["userstyles"],
        "templates": ["userstyle"],
        "harnesses": ["userstyles"],
        "fixtures": [],
        "tutorials": ["core-utilities"],
        "docs": ["WEB-USERSTYLES.md"],
        "search_terms": ["UserCSS", "userstyle", "Stylus", "CSS"],
    },
]

ENTRY_POINTS = [
    {"path": "AGENTS.md", "use": "Mandatory agent rules and read order."},
    {"path": "llms.txt", "use": "Short AI-oriented repository map and constraints."},
    {"path": "README.md", "use": "Human/AI overview, quick starts and top-level map."},
    {"path": "docs/AI-INDEX.md", "use": "Curated domain map and discovery instructions."},
    {"path": "docs/AI-CATALOG.json", "use": "Generated machine-readable inventory of repository-visible resource paths and domains."},
    {"path": "docs/AGENT_GUIDE.md", "use": "Tool discovery, invocation safety and conventions."},
    {"path": "docs/AI-CATALOG.min.json", "use": "Compact generated tool and requirement lookup."},
    {"path": "tools/manifest.json", "use": "Authoritative generated index of every runnable tool."},
    {"path": "templates/README.md", "use": "Template directory index."},
    {"path": "vendor/README.md", "use": "Vendored packages and license locations."},
    {"path": "docs/PREREQUISITES.md", "use": "Required local tools and platform setup."},
    {"path": "docs/RESOURCES.md", "use": "Vendoring and external-binary policy."},
    {"path": "tools/ci/run-all-checks.sh", "use": "Full Linux/local cross-repository validation."},
]


def list_files(base: str) -> list[dict]:
    records = []
    if not os.path.isdir(os.path.join(ROOT, base)):
        return records
    output = subprocess.check_output(
        ["git", "-C", ROOT, "ls-files", "-co", "--exclude-standard", "--", base],
        text=True,
    )
    for rel in sorted(line.strip().replace(os.sep, "/") for line in output.splitlines() if line.strip()):
        if base == "docs" and rel == "docs/AI-CATALOG.json":
            continue
        if os.path.isfile(os.path.join(ROOT, rel)):
            records.append({"path": rel})
    return records


def tool_counts() -> dict[str, int]:
    manifest_path = os.path.join(ROOT, "tools", "manifest.json")
    try:
        manifest = json.load(open(manifest_path, encoding="utf-8"))
        counts: dict[str, int] = {}
        for item in manifest["tools"]:
            key = item["category"]
            counts[key] = counts.get(key, 0) + 1
        return counts
    except (OSError, ValueError, KeyError):
        return {}


def make_catalog() -> dict:
    tools = tool_counts()
    domains = []
    for item in DOMAINS:
        domain = dict(item)
        domain["tool_count"] = sum(tools.get(name, 0) for name in item["tools"])
        domains.append(domain)
    files = {}
    for group in ("docs", "templates", "harnesses", "fixtures", "tutorials", "vendor"):
        files[group] = list_files(group)
    return {
        "catalog_version": 1,
        "repository": "aitools",
        "purpose": "AI-ingestible toolbox of executable tools, reusable templates, offline harnesses, fixtures, tutorials and locally vendored libraries.",
        "constraints": [
            "Windows support targets Windows 11 x64; do not add Windows ARM64 targets.",
            "Game development support is Godot 4 and Kotlin/C++ only; do not add Unreal or Unity.",
            "Prefer repository-local files. Vendored third-party code must include its license.",
            "The repository is a toolbox, not a reference library; do not duplicate the separate DevTools reference library.",
            "Before running a tool, read its help. Dry-run mutating operations first and check exit status.",
            "Keep credentials out of source, logs, fixtures and browser-delivered files.",
        ],
        "entry_points": ENTRY_POINTS,
        "authoritative_tool_index": "tools/manifest.json",
        "domain_map": domains,
        "file_inventory": files,
        "validation": {
            "full_local_suite": "bash tools/ci/run-all-checks.sh",
            "windows_suite": "pwsh -NoProfile -File tools/ci/run-all-checks.ps1",
            "github_actions": ".github/workflows/ci.yml",
        },
    }


def main() -> int:
    catalog = make_catalog()
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(catalog, f, indent=2, ensure_ascii=False)
        f.write("\n")
    file_count = sum(len(v) for v in catalog["file_inventory"].values())
    print(f"Wrote {OUT}: {len(catalog['domain_map'])} domains, {file_count} repository-visible files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
