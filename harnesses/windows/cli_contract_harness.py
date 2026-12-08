#!/usr/bin/env python3
"""Language-agnostic black-box CLI contract test harness."""
import argparse
import json
import re
import subprocess
import sys


def main() -> int:
    ap = argparse.ArgumentParser(description="Run JSON CLI contract tests against any executable or command.")
    ap.add_argument("--contract", required=True, help="Path to JSON contract file")
    ap.add_argument("--cmd", required=True, help="Command prefix to invoke (e.g. 'python3 app.py')")
    args = ap.parse_args()

    spec = json.load(open(args.contract, encoding="utf-8"))
    base_cmd = args.cmd.split()
    failed = 0

    for case in spec.get("cases", []):
        name = case["name"]
        argv = base_cmd + case.get("args", [])
        proc = subprocess.run(
            argv,
            input=case.get("stdin", ""),
            text=True,
            capture_output=True,
            timeout=case.get("timeout_sec", 15),
        )
        ok = True
        if "exit_code" in case and proc.returncode != case["exit_code"]:
            print(f"FAIL [{name}]: exit {proc.returncode} != {case['exit_code']}", file=sys.stderr)
            ok = False
        if "stdout_regex" in case and not re.search(case["stdout_regex"], proc.stdout):
            print(f"FAIL [{name}]: stdout {proc.stdout!r} did not match /{case['stdout_regex']}/", file=sys.stderr)
            ok = False
        if ok:
            print(f"PASS [{name}]")
        else:
            failed += 1

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
