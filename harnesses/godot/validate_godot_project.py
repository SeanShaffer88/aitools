#!/usr/bin/env python3
"""Validate Godot 4 project.godot, .tscn, .gdextension, .gdshader, and .gd files."""
import argparse
import os
import re
import sys


def validate_dir(root: str) -> int:
    errors = []
    checked = 0

    for dp, _, files in os.walk(root):
        for f in sorted(files):
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, root)
            text = open(full, encoding="utf-8", errors="replace").read()

            if f == "project.godot":
                checked += 1
                if "config_version=5" not in text:
                    errors.append(f"{rel}: expected Godot 4 config_version=5")
            elif f.endswith(".gdextension"):
                checked += 1
                if "[configuration]" not in text or "entry_symbol" not in text:
                    errors.append(f"{rel}: missing [configuration] or entry_symbol")
                if "[libraries]" not in text:
                    errors.append(f"{rel}: missing [libraries]")
            elif f.endswith(".tscn"):
                checked += 1
                if not text.lstrip().startswith("[gd_scene"):
                    errors.append(f"{rel}: missing [gd_scene header")
                for m in re.finditer(r'path="res://([^"]+)"', text):
                    res_path = os.path.join(root, m.group(1))
                    if not os.path.isfile(res_path):
                        errors.append(f"{rel}: missing referenced resource res://{m.group(1)}")
            elif f.endswith(".gdshader"):
                checked += 1
                if not re.search(r"^\s*shader_type\s+(canvas_item|spatial|particles|sky|fog)\s*;", text, re.M):
                    errors.append(f"{rel}: missing valid shader_type declaration")
            elif f.endswith(".gd"):
                checked += 1
                if not re.search(r"^\s*(extends|class_name)\s+", text, re.M):
                    errors.append(f"{rel}: missing extends or class_name")

    if errors:
        for e in errors:
            print(f"FAIL {e}", file=sys.stderr)
        return 1
    print(f"OK   validated {checked} Godot 4 artifacts in {root}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate Godot 4 project and shader/GDExtension files.")
    ap.add_argument("dirs", nargs="+", help="Godot 4 project or template directories")
    args = ap.parse_args()
    rc = 0
    for d in args.dirs:
        rc |= validate_dir(d)
    return rc


if __name__ == "__main__":
    sys.exit(main())
