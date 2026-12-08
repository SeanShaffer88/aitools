#!/usr/bin/env python3
"""Deterministic JSON boundary/edge-case fuzzer for CLI stdin parsers."""
import argparse
import subprocess
import sys

CORPUS = [
    "{}",
    "[]",
    "null",
    '{"unicode":"\\u0000\\u2603\\ud83d\\ude00"}',
    '{"big_int":9007199254740993,"neg":-1e308}',
    '{"nested":' + '{"a":' * 32 + '1' + '}' * 32 + '}',
    '{"empty_key":""}',
    'not-json-at-all',
    '',
]


def main() -> int:
    ap = argparse.ArgumentParser(description="Feed edge-case JSON payloads to a command via stdin.")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd:
        ap.error("Provide command after --")

    crashes = 0
    for i, payload in enumerate(CORPUS):
        p = subprocess.run(cmd, input=payload, text=True, capture_output=True)
        if p.returncode < 0:
            print(f"CRASH case {i} (signal {-p.returncode})", file=sys.stderr)
            crashes += 1
    if crashes:
        return 1
    print(f"OK   fuzzed {len(CORPUS)} JSON edge cases with 0 crashes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
