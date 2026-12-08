#!/usr/bin/env python3
"""Statistical CLI benchmark harness (warmup, min/median/p95/max ms, optional latency budget)."""
import argparse
import json
import statistics
import subprocess
import sys
import time


def percentile(vals: list[float], p: float) -> float:
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark a command N times and report latency percentiles.")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--fail-over-ms", type=float, default=0.0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    args = ap.parse_args()
    cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
    if not cmd:
        ap.error("Provide command after --")

    for _ in range(max(0, args.warmup)):
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    times = []
    for _ in range(max(1, args.runs)):
        t0 = time.perf_counter()
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        times.append((time.perf_counter() - t0) * 1000.0)

    res = {
        "runs": len(times),
        "min_ms": round(min(times), 3),
        "median_ms": round(statistics.median(times), 3),
        "p95_ms": round(percentile(times, 95), 3),
        "max_ms": round(max(times), 3),
    }
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"runs={res['runs']} min={res['min_ms']}ms median={res['median_ms']}ms p95={res['p95_ms']}ms max={res['max_ms']}ms")

    if args.fail_over_ms > 0 and res["p95_ms"] > args.fail_over_ms:
        print(f"FAIL: p95 {res['p95_ms']}ms exceeded budget {args.fail_over_ms}ms", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
