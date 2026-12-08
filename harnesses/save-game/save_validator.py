#!/usr/bin/env python3
"""Validate and migrate versioned game save JSON files (v1 -> v2 with SHA-256 payload integrity)."""
import argparse
import hashlib
import json
import sys


def compute_checksum(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def migrate_v1_to_v2(data: dict) -> dict:
    if data.get("schema_version") == 2:
        return data
    if data.get("schema_version") != 1:
        raise ValueError(f"Unsupported schema_version: {data.get('schema_version')}")
    payload = {
        "player_name": data["player_name"],
        "level": int(data.get("level", 1)),
        "gold": int(data.get("gold", 0)),
        "inventory": list(data.get("inventory", [])),
    }
    return {
        "schema_version": 2,
        "checksum": compute_checksum(payload),
        "payload": payload,
    }


def validate_v2(data: dict) -> list[str]:
    errs = []
    if data.get("schema_version") != 2:
        errs.append(f"Expected schema_version=2, got {data.get('schema_version')}")
    payload = data.get("payload")
    if not isinstance(payload, dict):
        errs.append("Missing object 'payload'")
        return errs
    for k in ("player_name", "level", "gold", "inventory"):
        if k not in payload:
            errs.append(f"payload missing '{k}'")
    expected = compute_checksum(payload)
    if data.get("checksum") != expected:
        errs.append(f"checksum mismatch (expected {expected[:12]}..., got {str(data.get('checksum'))[:12]}...)")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate or migrate versioned save-game JSON.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pv = sub.add_parser("validate")
    pv.add_argument("file")
    pm = sub.add_parser("migrate")
    pm.add_argument("src")
    pm.add_argument("--out", required=True)
    args = ap.parse_args()

    if args.cmd == "validate":
        data = json.load(open(args.file, encoding="utf-8"))
        errs = validate_v2(data)
        if errs:
            for e in errs:
                print(f"FAIL {e}", file=sys.stderr)
            return 1
        print(f"OK   valid v2 save: {args.file}")
        return 0
    if args.cmd == "migrate":
        src = json.load(open(args.src, encoding="utf-8"))
        out_data = migrate_v1_to_v2(src)
        open(args.out, "w", encoding="utf-8", newline="\n").write(json.dumps(out_data, indent=2) + "\n")
        print(f"OK   migrated {args.src} -> {args.out} (v2)")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
