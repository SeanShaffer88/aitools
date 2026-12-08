#!/usr/bin/env python3
import argparse
import json
import sys


def render_table(rows: list[dict]) -> str:
    headers = list(rows[0].keys())
    widths = {h: max(len(h), *(len(str(r[h])) for r in rows)) for h in headers}
    line = " | ".join(h.ljust(widths[h]) for h in headers)
    sep = "-+-".join("-" * widths[h] for h in headers)
    body = [" | ".join(str(r[h]).ljust(widths[h]) for h in headers) for r in rows]
    return "\n".join([line, sep, *body])


def main() -> int:
    ap = argparse.ArgumentParser(description="Zero-dependency CLI/TUI starter")
    ap.add_argument("--json", action="store_true", help="Emit JSON output")
    args = ap.parse_args()
    rows = [
        {"target": "Windows 11 x64", "status": "ready"},
        {"target": "Godot 4", "status": "ready"},
        {"target": "WoW Addons", "status": "ready"},
    ]
    if args.json:
        print(json.dumps({"ok": True, "items": rows}, indent=2))
    else:
        print(render_table(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
