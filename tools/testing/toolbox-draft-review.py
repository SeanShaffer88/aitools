"""Plan one audited local draft and check it without applying it."""

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
from toolbox_run_control import audited_external, digest_file, real_path

HERE = Path(__file__).resolve().parent
VERSION = 1


def import_local(filename, ident):
    spec = importlib.util.spec_from_file_location(ident, HERE / filename)
    if not spec or not spec.loader:
        raise ValueError("a Toolbox dependency is missing")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode("ascii")


def git_state(root, git_tools):
    git_tools.check_filters(root)
    branch = git_tools.git_value(root, ["branch", "--show-current"])
    if not branch.startswith("toolbox/") or not git_tools.TASK.fullmatch(branch[8:]):
        raise ValueError("use a separate Git task branch created by Toolbox")
    dirty, _ = git_tools.git(root, ["status", "--porcelain=v1", "-z", "--untracked-files=normal"])
    if dirty:
        raise ValueError("the task work area contains uncommitted changes")
    return branch, git_tools.revision(root, "HEAD")


def make_plan(args):
    git_tools = import_local("toolbox-git-task.py", "review_git_tools")
    draft_tools = import_local("toolbox-model-draft.py", "review_draft_tools")
    root, names = draft_tools.selected_paths(args)
    git_tools.read_root(root)
    branch, commit = git_state(root, git_tools)
    raw, _ = git_tools.git(root, ["ls-files", "-z", "--error-unmatch", "--", names[0]])
    if raw != names[0].encode("utf-8") + b"\0":
        raise ValueError("the draft target must be a tracked file")
    runner = real_path(args.runner)
    if runner.name != "dev_helper.py":
        raise ValueError("use the approved local drafting tool")
    policy = real_path(args.policy)
    marker = {
        "schema": VERSION, "workspace": str(root), "branch": branch, "commit": commit,
        "file": names[0], "context": names[1:], "inputs": {name: digest_file(real_path(root / name))
                                                         for name in names},
        "policy_sha256": digest_file(policy), "task_sha256": sha(args.task.encode("utf-8")),
        "runner_sha256": digest_file(runner),
        "draft_tool_sha256": digest_file(HERE / "toolbox-model-draft.py"),
        "patch_tool_sha256": digest_file(HERE / "toolbox-patch-check.py"),
    }
    return dict(marker, plan_sha256=sha(canonical(marker)))


def read_subcommand(script, arguments):
    command = [str(Path(sys.executable).resolve()), "-E", "-s", "-B", "-X", "utf8",
               str(HERE / script), *[str(v) for v in arguments]]
    with audited_external(command) as event:
        run = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=False)
        event.update(status="finished", exit_code=run.returncode)
    if len(run.stdout) > 128 * 1024:
        raise ValueError("a tool response exceeded the review limit")
    try:
        out = json.loads(run.stdout)
    except (UnicodeError, ValueError):
        return run.returncode, {}
    return run.returncode, out if type(out) is dict else {}


def run_review(args, plan):
    if args.approve_sha256 != plan["plan_sha256"]:
        raise ValueError("the approved plan does not match; no draft started")
    base = {"schema": VERSION, "plan_sha256": plan["plan_sha256"],
            "model_attempted": True, "source_modified_by_tool": False,
            "patch_applied": False, "tests_run": False}
    flags = ["--runner", args.runner, "--workspace", args.workspace, "--policy", args.policy,
             "--file", args.file, "--task", args.task]
    flags.extend(v for name in args.context for v in ("--context", name))
    exit_code, result = read_subcommand("toolbox-model-draft.py", flags)
    # Re-read the same selected bytes and Git state before inspecting the result.
    try:
        current = make_plan(args)
    except (ValueError, OSError):
        current = {}
    if current.get("plan_sha256") != plan["plan_sha256"]:
        return dict(base, status="needs_review", reason="the approved work area changed"), 1
    if exit_code or result.get("status") != "draft" or not isinstance(result.get("patch"), str):
        return dict(base, status="needs_review", reason="the local model did not return a usable draft"), 1
    patch = real_path(result["patch"])
    jobs = real_path(Path(args.runner).parent / "jobs", directory=True)
    if (patch.name != "proposal.patch" or patch.parent.parent != jobs
            or not patch.parent.name.startswith("draft-")):
        return dict(base, status="needs_review", reason="the draft path is outside the local review folder"), 1
    code, review = read_subcommand("toolbox-patch-check.py",
                                  [patch, "--root", args.workspace, "--allow", args.file, "--max-offset", 0])
    try:
        still_current = make_plan(args).get("plan_sha256") == plan["plan_sha256"]
    except (OSError, ValueError):
        still_current = False
    if not still_current:
        return dict(base, status="needs_review", reason="the approved work area changed"), 1
    targets = review.get("targets")
    if (code or review.get("status") != "review_only" or review.get("originals_modified") is not False
            or not isinstance(targets, list) or len(targets) != 1
            or type(targets[0]) is not dict or targets[0].get("file") != args.file):
        return dict(base, status="needs_review", reason="the proposed patch did not pass the exact check"), 1
    return dict(base, status="review_only", patch=str(patch), targets=targets), 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--runner", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--context", action="append", default=[])
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--approve-sha256")
    args = parser.parse_args(argv)
    try:
        plan = make_plan(args)
        if args.run:
            result, code = run_review(args, plan)
        else:
            if args.approve_sha256:
                raise ValueError("use an approval hash only with --run")
            result, code = dict(plan, status="planned", model_attempted=False,
                                patch_applied=False, tests_run=False), 0
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        result, code = {"schema": VERSION, "status": "refused", "reason": str(exc),
                        "patch_applied": False, "tests_run": False}, 2
    print(json.dumps(result, ensure_ascii=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
