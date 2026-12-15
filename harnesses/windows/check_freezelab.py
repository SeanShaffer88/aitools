"""Run both FreezeLab modes and distinguish a negative control from a crash."""

import json
from pathlib import Path
import subprocess
import sys


def main():
    harness = Path(__file__).with_name("freezelab.py")
    for mode, expected in (("responsive", 0), ("blocking", 1)):
        result = subprocess.run(
            [sys.executable, str(harness), "--mode", mode],
            capture_output=True, text=True, timeout=25,
        )
        print(result.stdout, end="")
        report = json.loads(result.stdout)
        if (result.returncode != expected or report.get("mode") != mode
                or report.get("pass") != (expected == 0)):
            raise RuntimeError(f"unexpected FreezeLab result: {result.stderr}")
        if mode == "blocking" and (
            report["switch_ms_since_start"] <= report["max_dispatch_ms"]
            or report["heartbeat_before_finish"]
        ):
            raise RuntimeError("blocking control did not demonstrate stalled dispatch")


if __name__ == "__main__":
    main()
