"""Qualify Graphify's local Python lookup and keep Toolbox checks independent."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = ("tools/testing/ctxroute.py", "harnesses/testing/test_ctxroute.py")


def verify(graphify, work_root):
    keys = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME",
            "USERPROFILE", "LOCALAPPDATA", "APPDATA", "LANG"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keys}
    env.update(GRAPHIFY_NO_AUTO_REFRESH="1", PYTHONDONTWRITEBYTECODE="1",
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    with tempfile.TemporaryDirectory(prefix="toolbox-code-map-", dir=work_root) as name:
        tmp = Path(name)
        src = tmp / "input"
        out = tmp / "output"
        out.mkdir()
        for filename in FILES:
            target = src / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / filename, target)
        source = src / FILES[0]
        original = {name: (src / name).read_bytes() for name in FILES}

        def run(*args, statuses=(0,)):
            result = subprocess.run(args, check=False, cwd=src, env=env, timeout=60,
                                    capture_output=True, text=True, encoding="utf-8")
            if result.returncode not in statuses:
                label = Path(args[2]).name if args[0] == sys.executable and len(args) > 2 else Path(args[0]).name
                detail = result.stdout[:400] or result.stderr[:400]
                raise ValueError(f"{label}, exit {result.returncode}: {detail.strip()}")
            return result.stdout

        def require(condition, message):
            if not condition:
                raise ValueError(message)

        run("git", "init", "-q")
        run("git", "add", "--", *FILES)
        git_commit = ("git", "-c", "user.name=Toolbox Fixture", "-c",
                      "user.email=fixture@example.invalid", "commit", "-qm")
        run(*git_commit, "Public source fixture")
        base = run("git", "rev-parse", "HEAD").strip()
        # A harmless saved change exercises the same planner used on projects.
        source.write_bytes(original[FILES[0]] + b"\n# Toolbox fixture marker.\n")
        run("git", "add", "--", FILES[0])
        run(*git_commit, "Saved fixture change")
        expected = {name: (src / name).read_bytes() for name in FILES}

        run(graphify, "extract", ".", "--code-only", "--max-workers", "1", "--out", str(out))
        graph = str(out / "graphify-out/graph.json")
        definition = run(graphify, "def", "read_packet", "--graph", graph)
        callers = run(graphify, "callers", "read_packet", "--graph", graph)
        run(graphify, "def", "synthetic_missing_symbol", "--graph", graph, statuses=(4,))
        lines = expected[FILES[0]].decode().splitlines()
        def_line = next(i for i, line in enumerate(lines, 1) if line.startswith("def read_packet("))
        call_line = next(i for i, line in enumerate(lines, 1)
                         if " = read_packet(args.packet)" in line)
        require(f"{FILES[0]}:{def_line}" in definition, "definition did not match source")
        require(f"{FILES[0]}:{call_line}" in callers and "main()" in callers,
                "caller did not match source")

        head = run("git", "rev-parse", "HEAD").strip()
        packet = json.loads(run(sys.executable, "-B", str(ROOT / "tools/testing/ctxslice.py"),
                               "symbol", "--root", str(src), "--file", FILES[0],
                               "--name", "read_packet", "--revision", head, "--budget", "3500"))
        require(packet["revision"] == head and packet["snapshot"] == "commit",
                "ctxslice did not bind the packet to the graph's saved source")
        require(any(row["file"] == FILES[0] and row["start_line"] <= def_line <= row["end_line"]
                    for row in packet["slices"]), "ctxslice did not cover the verified definition")
        plan = json.loads(run(sys.executable, "-B", str(ROOT / "tools/testing/toolbox-check-plan.py"),
                             "--repo", str(src), "--base", base, "--head", "HEAD", "--recipe",
                             str(ROOT / "fixtures/testing/toolbox-check-plan/starter.json")))
        selected = {row["id"] for row in plan["checks"]}
        require({"source", "release"} <= selected and not plan["checks_ran"]
                and not plan["release_requirements_waived"], "planner lost a required check")
        require(all((src / name).read_bytes() == data for name, data in expected.items()),
                "the index or planner changed source bytes")
        require(not run("git", "status", "--porcelain"), "the scratch source tree is not clean")
        return {"definition": "pass", "direct_caller": "pass", "missing_symbol": "pass",
                "bounded_slice": "pass", "source_and_required_release_checks": "pass",
                "source_unchanged": True, "checks_executed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graphify", required=True, type=Path,
                        help="explicit path to a reviewed Graphify executable")
    parser.add_argument("--work-root", type=Path, required=True,
                        help="existing scratch parent with a normal, fully spelled path")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(str(args.graphify.resolve(strict=True)), args.work_root.resolve(strict=True)), sort_keys=True))
    except (ValueError, OSError, StopIteration, subprocess.TimeoutExpired) as exc:
        print(f"Code-map pilot failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
