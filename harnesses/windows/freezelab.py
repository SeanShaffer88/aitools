"""Check a synthetic Windows UI dispatcher under a deliberately slow preview."""

import argparse
import json
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("responsive", "blocking"), default="responsive")
    parser.add_argument("--max-dispatch-ms", type=int, default=300)
    args = parser.parse_args()
    if not 1 <= args.max_dispatch_ms <= 600:
        parser.error("--max-dispatch-ms must be between 1 and 600")
    if sys.platform != "win32":
        parser.error("requires Windows 11 x64 and Python")
    fixture = Path(__file__).with_name("freezelab_fixture.py")
    try:
        process = subprocess.run(
            [sys.executable, str(fixture), args.mode],
            capture_output=True, text=True, timeout=20, check=True,
        )
        events = []
        for line in process.stdout.splitlines():
            label, elapsed_ms = line.split(":", 1)
            events.append({"event": label, "ms": int(elapsed_ms)})
        times = {event["event"]: event["ms"] for event in events}
        switch_ms = times["switch_applied"] - times["started"]
        cancel_ms = times["cancel_applied"] - times["started"]
        request_ms = times["switch_requested"]
        finish_ms = times["preview_finished"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
        print(json.dumps({"pass": False, "error": str(error)}))
        return 1

    heartbeat_before_finish = any(
        event["event"] == "heartbeat" and event["ms"] < finish_ms
        for event in events
    )
    passed = (
        max(switch_ms, cancel_ms) <= args.max_dispatch_ms
        and 0 <= request_ms <= switch_ms <= cancel_ms < finish_ms
        and heartbeat_before_finish
        and "stale_preview_discarded" in times
        and "stale_preview_applied" not in times
    )
    print(json.dumps({
        "mode": args.mode, "pass": passed, "max_dispatch_ms": args.max_dispatch_ms,
        "switch_ms_since_start": switch_ms, "cancel_ms_since_start": cancel_ms,
        "switch_queue_ms": switch_ms - request_ms,
        "heartbeat_before_finish": heartbeat_before_finish, "events": events,
    }))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
