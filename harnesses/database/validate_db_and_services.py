#!/usr/bin/env python3
"""Validate SQLite embedded DB kits (including live SQLite migration/CRUD test) and Windows 11 x64 service kits."""
import importlib.util
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(SCRIPT_DIR))
ARM64_RE = re.compile(r"\b(arm64|aarch64|win-arm64)\b", re.IGNORECASE)


def main() -> int:
    failed = 0

    # 1. Validate Windows 11 x64 service kits (XML/csproj + zero ARM64)
    svc_dir = os.path.join(REPO_ROOT, "templates", "windows-services")
    expected_svc = {"dotnet-windows-service-x64", "rust-win-tray-x64", "win-scheduled-task-x64"}
    found_svc = set(d for d in os.listdir(svc_dir) if os.path.isdir(os.path.join(svc_dir, d)))
    if expected_svc - found_svc:
        print(f"FAIL: missing service kits: {sorted(expected_svc - found_svc)}", file=sys.stderr)
        failed += 1
    for kit in sorted(found_svc):
        kdir = os.path.join(svc_dir, kit)
        n = 0
        for dp, _, files in os.walk(kdir):
            for f in files:
                n += 1
                full = os.path.join(dp, f)
                txt = open(full, encoding="utf-8", errors="replace").read()
                if ARM64_RE.search(txt):
                    print(f"FAIL: ARM64 reference in {full}", file=sys.stderr)
                    failed += 1
                if f.endswith((".csproj", ".xml")):
                    ET.fromstring(txt)
        print(f"OK   templates/windows-services/{kit} ({n} files, 0 ARM64 targets)")

    # 2. Validate SQLite kits + run live Python sqlite3 migration & KV CRUD test
    db_dir = os.path.join(REPO_ROOT, "templates", "database")
    for kit in ("sqlite-python", "sqlite-cpp", "sqlite-rust", "sqlite-kotlin-android"):
        if not os.path.isdir(os.path.join(db_dir, kit)):
            print(f"FAIL: missing database kit {kit}", file=sys.stderr)
            failed += 1
        else:
            print(f"OK   templates/database/{kit}")

    spec = importlib.util.spec_from_file_location("sqlite_kit_db", os.path.join(db_dir, "sqlite-python", "db.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with tempfile.TemporaryDirectory() as td:
        conn = mod.open_db(os.path.join(td, "test.db"))
        applied = mod.migrate(conn, os.path.join(db_dir, "sqlite-python", "migrations"))
        assert applied == 1, f"expected 1 migration, got {applied}"
        assert mod.migrate(conn, os.path.join(db_dir, "sqlite-python", "migrations")) == 0
        mod.kv_set(conn, "theme", "dark")
        assert mod.kv_get(conn, "theme") == "dark"
        conn.close()
    print("OK   live SQLite WAL migration + CRUD test passed")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
