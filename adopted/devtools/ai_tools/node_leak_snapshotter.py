"""Run a scene teardown probe and report original nodes that survive the transition."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .common import finish, finding
from .godot_test_harness import launch, project_entry
from .godot_project import project_root

MARKER = "DEVTOOLS_NODE_LEAK "
RUNNER = Path(__file__).parent / "godot_scripts" / "node_leak_probe.gd"


def parse_probe(output: str) -> dict:
    rows = [line[len(MARKER):] for line in output.splitlines() if line.startswith(MARKER)]
    if len(rows) != 1:
        raise ValueError("expected exactly one DEVTOOLS_NODE_LEAK report line")
    result = json.loads(rows[0])
    if not isinstance(result, dict) or result.get("schemaVersion") != 1 or not isinstance(result.get("survivors"), list):
        raise ValueError("invalid node leak report envelope")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--godot", required=True, type=Path, help="explicit local Godot executable")
    parser.add_argument("--scene", required=True, help="scene to instantiate then tear down")
    parser.add_argument("--after-scene", help="optional second scene to instantiate after teardown")
    parser.add_argument("--settle-frames", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--allow-project-code", action="store_true",
                        help="acknowledge that selected scene scripts will run")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not args.allow_project_code:
            raise ValueError("refusing to run project code without --allow-project-code")
        if not 1 <= args.settle_frames <= 600 or not 1 <= args.timeout <= 3600:
            raise ValueError("settle frames must be 1..600 and timeout 1..3600")
        root = project_root(args.project)
        if args.godot.is_symlink() or not args.godot.is_file():
            raise ValueError("--godot must be an explicit regular local executable path")
        godot = args.godot.resolve(strict=True)
        scene = project_entry(root, args.scene, (".tscn", ".scn"))
        after_scene = project_entry(root, args.after_scene, (".tscn", ".scn")) if args.after_scene else ""
        command = [str(godot), "--headless", "--path", str(root), "--script", str(RUNNER), "--",
                   "--scene", scene, "--settle-frames", str(args.settle_frames)]
        if after_scene:
            command += ["--after-scene", after_scene]
        run = launch(command, root, args.timeout)
        findings = []
        if not run["passed"]:
            findings.append(finding("HeadlessRunFailed", scene, "error", "Godot teardown probe failed or timed out",
                                    exitCode=run["exitCode"], timedOut=run["timedOut"],
                                    engineErrors=run["engineErrors"][:10]))
            snapshot = None
        else:
            snapshot = parse_probe(run["stdout"])
            if snapshot["survivors"]:
                findings.append(finding("SceneNodesSurvivedTeardown", scene, "error",
                                        "one or more nodes from the original scene remained alive after queue_free and two frames",
                                        survivors=snapshot["survivors"]))
        return finish("NodeLeakSnapshotter", findings, args.text, project=str(root),
                      scene=scene, afterScene=after_scene or None, snapshot=snapshot,
                      telemetry=False, networkAccess="NotPerformed",
                      limitations=["Tracks weak references to nodes instantiated from the selected scene; it does not measure native allocations, GPU resources, or leaks created and freed before the snapshot.",
                                   "Runs project code after explicit acknowledgement; this is not an OS or network sandbox."])
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return finish("NodeLeakSnapshotter", [finding("SetupError", str(args.project), "error", str(exc))],
                      args.text, telemetry=False, networkAccess="NotPerformed")


if __name__ == "__main__":
    raise SystemExit(main())
