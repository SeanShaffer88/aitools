"""Check local headroom and a recent, target-bound bench observation."""
import argparse
import ctypes
import datetime as dt
import json
from pathlib import Path
import shutil
import sys

MIB = 1024**2


def ram_mib():
    if sys.platform == "win32":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                (name, ctypes.c_uint64) for name in
                ("total", "available", "page", "page_free", "virtual",
                 "virtual_free", "extended")]
        record = MemoryStatus()
        record.length = ctypes.sizeof(record)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(record)):
            return record.available // MIB
    if sys.platform.startswith("linux"):
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return None


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def read_facts(path, target, kind, max_age):
    with path.open("rb") as source:
        raw = source.read(16385)
    if len(raw) > 16384:
        raise ValueError("too large")
    obj = json.loads(raw, object_pairs_hook=unique)
    keys = {"schema_version", "target", "kind", "observed_at", "reservation",
            "state", "method", "responded"}
    if (not isinstance(obj, dict) or obj.keys() != keys
            or type(obj["schema_version"]) is not int or obj["schema_version"] != 1
            or any(not isinstance(obj[key], str)
                   for key in keys - {"schema_version", "responded"})
            or type(obj["responded"]) is not bool):
        raise ValueError("invalid facts schema")
    if obj["target"] != target or obj["kind"] != kind:
        return None, "target or kind mismatch"
    timestamp = obj["observed_at"]
    if not timestamp.endswith("Z"):
        raise ValueError("expected UTC timestamp ending in Z")
    when = dt.datetime.fromisoformat(timestamp[:-1] + "+00:00")
    age = (dt.datetime.now(dt.timezone.utc) - when).total_seconds()
    if not 0 <= age <= max_age:
        return None, "stale or future observation"
    return obj, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, help="exact stable VM ID or emulator serial")
    parser.add_argument("--kind", required=True, choices=("virtualbox", "android-emulator"))
    parser.add_argument("--facts", type=Path, required=True, help="trusted local observation JSON")
    parser.add_argument("--disk-path", type=Path, default=Path("."))
    parser.add_argument("--min-ram-mib", type=int, required=True)
    parser.add_argument("--min-disk-mib", type=int, required=True)
    parser.add_argument("--max-age-seconds", type=int, default=120)
    args = parser.parse_args()
    if (not args.target.strip() or min(args.min_ram_mib, args.min_disk_mib) < 1
            or not 1 <= args.max_age_seconds <= 900):
        parser.error("nonempty target, positive thresholds, and age of 1 to 900 seconds required")
    checks = {}

    def add(key, passed, reason):
        checks[key] = {"pass": passed, "reason": reason}

    for key, read, limit in (
        ("ram", ram_mib, args.min_ram_mib),
        ("disk", lambda: shutil.disk_usage(args.disk_path).free // MIB, args.min_disk_mib),
    ):
        try:
            value = read()
        except (OSError, ValueError):
            value = None
        add(key, value is not None and value >= limit,
            "host counter unavailable" if value is None else f"{value} MiB available; need {limit}")
    try:
        data, error = read_facts(args.facts, args.target, args.kind, args.max_age_seconds)
    except (OSError, ValueError, RecursionError):
        data, error = None, "missing or invalid observation"
    if data is None:
        for key in ("reservation", "target_state", "response"):
            add(key, False, error)
    else:
        free = data["reservation"] == "clear"
        windows = args.kind == "virtualbox"
        state = "running" if windows else "attached"
        method = "desktop-input" if windows else "read-only-android-probe"
        running = data["state"] == state
        response = data["method"] == method and data["responded"]
        add("reservation", free, "reported clear; not a lock" if free else "busy or unknown")
        add("target_state", running, f"reported {state}" if running else "not ready or unknown")
        add("response", response, f"reported successful {method}" if response
            else f"no successful {method} observation")
    ready = all(check["pass"] for check in checks.values())
    print(json.dumps({"schema_version": 1, "ready": ready, "checks": checks,
                      "target_facts_are_attested": True}, indent=2))
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
