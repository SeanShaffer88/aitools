"""Run a fixed-seed Godot headless scene probe and compare compact snapshots."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .common import finish, finding
from .godot_test_harness import launch, project_entry
from .godot_project import project_root

MARKER = "DEVTOOLS_DETERMINISM "
RUNNER = Path(__file__).parent / "godot_scripts" / "determinism_runner.gd"


def parse_snapshot(output: str) -> dict:
    rows = [line[len(MARKER):] for line in output.splitlines() if line.startswith(MARKER)]
    if len(rows) != 1:
        raise ValueError("expected exactly one DEVTOOLS_DETERMINISM snapshot line")
    value = json.loads(rows[0])
    if not isinstance(value, dict) or value.get("schemaVersion") != 1 or not isinstance(value.get("nodes"), list):
        raise ValueError("invalid determinism snapshot envelope")
    return value


def digest(snapshot: dict) -> str:
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(canonical).hexdigest()


def write_new(path: Path, value: dict) -> None:
    if path.is_symlink():
        raise ValueError("baseline output must not be a symlink")
    parent = path.parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("baseline output parent must already exist")
    destination = parent / path.name
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, sort_keys=True)
        stream.write("\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--godot", required=True, type=Path, help="explicit local Godot console executable")
    parser.add_argument("--scene", required=True, help="in-project res:// scene to instantiate")
    parser.add_argument("--seed", type=int, default=12345)
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--repeat", type=int, default=2, help="independent same-seed runs (2..10)")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--allow-project-code", action="store_true",
                        help="acknowledge that the selected Godot project code will run")
    output_group = parser.add_mutually_exclusive_group()
    output_group.add_argument("--baseline", type=Path, help="compare against an existing v1 snapshot baseline")
    output_group.add_argument("--write-baseline", type=Path, help="write first run to a new baseline JSON file")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not args.allow_project_code:
            raise ValueError("refusing to run project code without --allow-project-code")
        if not 1 <= args.frames <= 10_000 or not 2 <= args.repeat <= 10 or not 1 <= args.timeout <= 3600:
            raise ValueError("frames must be 1..10000, repeat 2..10, and timeout 1..3600")
        root = project_root(args.project)
        if args.godot.is_symlink() or not args.godot.is_file():
            raise ValueError("--godot must be an explicit regular local executable path")
        godot = args.godot.resolve(strict=True)
        scene = project_entry(root, args.scene, (".tscn", ".scn"))
        if not RUNNER.is_file():
            raise ValueError("checked-in Godot probe script is missing")
        command = [str(godot), "--headless", "--path", str(root), "--script", str(RUNNER), "--",
                   "--scene", scene, "--seed", str(args.seed), "--frames", str(args.frames)]
        snapshots, runs, findings = [], [], []
        for index in range(args.repeat):
            run = launch(command, root, args.timeout)
            runs.append({"run": index + 1, "exitCode": run["exitCode"], "timedOut": run["timedOut"],
                         "snapshotHash": None})
            if not run["passed"]:
                findings.append(finding("HeadlessRunFailed", scene, "error",
                                        f"Godot run {index + 1} failed or timed out", exitCode=run["exitCode"],
                                        timedOut=run["timedOut"], engineErrors=run["engineErrors"][:10]))
                continue
            try:
                snapshot = parse_snapshot(run["stdout"])
            except (ValueError, json.JSONDecodeError) as exc:
                findings.append(finding("SnapshotMissing", scene, "error", str(exc), run=index + 1))
                continue
            snapshot_hash = digest(snapshot)
            runs[-1]["snapshotHash"] = snapshot_hash
            snapshots.append(snapshot)
        if snapshots and any(snapshot != snapshots[0] for snapshot in snapshots[1:]):
            findings.append(finding("NonDeterministicSnapshot", scene, "error",
                                    "same-seed headless runs produced different state snapshots",
                                    hashes=[digest(snapshot) for snapshot in snapshots]))
        baseline = None
        if args.baseline:
            if args.baseline.is_symlink() or not args.baseline.is_file() or args.baseline.stat().st_size > 2 * 1024 * 1024:
                raise ValueError("--baseline must be a regular JSON file no larger than 2 MiB")
            baseline = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
            if not isinstance(baseline, dict) or baseline.get("schemaVersion") != 1 or not isinstance(baseline.get("snapshot"), dict):
                raise ValueError("baseline must have schemaVersion 1 and a snapshot object")
            if snapshots and snapshots[0] != baseline["snapshot"]:
                findings.append(finding("BaselineMismatch", scene, "error",
                                        "current snapshot differs from the stored baseline",
                                        baselineHash=digest(baseline["snapshot"]), currentHash=digest(snapshots[0])))
        if args.write_baseline and len(snapshots) == args.repeat and not any(
                item.get("severity") == "error" for item in findings):
            write_new(args.write_baseline, {"schemaVersion": 1, "tool": "HeadlessDeterminismAuditor",
                                            "scene": scene, "seed": args.seed, "frames": args.frames,
                                            "snapshot": snapshots[0], "snapshotHash": digest(snapshots[0])})
        return finish("HeadlessDeterminismAuditor", findings, args.text, project=str(root), scene=scene,
                      seed=args.seed, frames=args.frames, runs=runs,
                      snapshot=snapshots[0] if snapshots else None,
                      telemetry=False, networkAccess="NotPerformed",
                      limitations=["Runs project scripts only after explicit --allow-project-code; this is not a sandbox or a network isolation boundary.",
                                   "The checked-in runner snapshots node transforms and exposed RandomNumberGenerator properties; hidden/global RNGs and external device state may not be observable."])
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return finish("HeadlessDeterminismAuditor", [finding("SetupError", str(args.project), "error", str(exc))],
                      args.text, telemetry=False, networkAccess="NotPerformed")


if __name__ == "__main__":
    raise SystemExit(main())
