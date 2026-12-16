"""Prepare a separate Git work area and local review notes without a network call."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from toolbox_run_control import audited_external, real_path

TASK = re.compile(r"[a-z][a-z0-9-]{0,39}\Z")
REV = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")
WINDOWS_DEVICE = re.compile(r"(?i)(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|\Z)")
FILE_LIMIT = 20000
BYTE_LIMIT = 256 * 1024 * 1024
GIT_OUTPUT_LIMIT = 4 * 1024 * 1024


def utf8(raw):
    return raw.decode("utf-8", errors="strict")


def git(root, command, *, codes=(0,), limit=GIT_OUTPUT_LIMIT, timeout=20):
    found = shutil.which("git")
    if found is None:
        raise ValueError("Git is not installed")
    exe = real_path(str(Path(found).resolve()))
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_OPTIONAL_LOCKS="0")
    argv = [str(exe), "--no-pager", "-c", f"core.hooksPath={os.devnull}",
            "-c", f"core.attributesFile={os.devnull}", "-c", "core.fsmonitor=false",
            "-c", "core.protectNTFS=true", "-c", "core.protectHFS=true",
            "-c", "submodule.recurse=false", "-C", str(root), *command]
    with tempfile.TemporaryFile() as output, audited_external(argv, cwd=root) as event:
        try:
            result = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.DEVNULL,
                                    check=False, timeout=timeout)
        except subprocess.TimeoutExpired:
            event.update(status="timed_out", exit_code=124)
            raise ValueError("Git reached its time limit; no automatic cleanup ran") from None
        event.update(status="finished", exit_code=result.returncode)
        if result.returncode not in codes:
            raise ValueError(f"Git returned {result.returncode}; no automatic cleanup ran")
        output.seek(0)
        raw = output.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Git output exceeds the inspection limit")
    return raw, result.returncode


def git_value(root, command, *, limit=8192):
    return utf8(git(root, command, limit=limit)[0]).strip()


def read_root(path):
    root = real_path(path, directory=True)
    reported = Path(git_value(root, ["rev-parse", "--show-toplevel"])).resolve()
    if reported != root:
        raise ValueError("select the top folder of a Git work area")
    return root


def revision(root, value):
    if not value or len(value) > 128 or any(c.isspace() for c in value):
        raise ValueError("choose a short Git base name or commit ID")
    sha = git_value(root, ["rev-parse", "--verify", "--end-of-options", value + "^{commit}"])
    if not REV.fullmatch(sha):
        raise ValueError("Git did not report a full commit ID")
    return sha


def safe_path(path):
    for part in path.split("/"):
        if (not part or part in {".", ".."} or part.endswith((" ", "."))
                or part.casefold() == ".git" or WINDOWS_DEVICE.match(part)
                or any(ord(c) < 32 or ord(c) == 127 or c in '\\:<>|?*"' for c in part)):
            raise ValueError("the Git tree contains a path that is not safe on Windows")
    return path


def check_filters(root):
    _, rc = git(root, ["config", "--includes", "--get-regexp", r"^filter\."], codes=(0, 1), limit=65536)
    if rc == 0:
        raise ValueError("the repository sets Git filters; use its reviewed setup instead")


def check_tree(root, sha):
    blocks = git(root, ["ls-tree", "-r", "-l", "-z", sha])[0].split(b"\0")
    if len(blocks) - 1 > FILE_LIMIT:
        raise ValueError("the source tree exceeds the file limit")
    names = set()
    dirs = set()
    actual_prefixes = {}
    byte_count = 0
    for row in blocks:
        if not row:
            continue
        control, path = utf8(row).split("\t", 1)
        mode, kind, _, size = control.split()
        if kind != "blob" or mode not in ("100644", "100755") or not size.isdecimal():
            raise ValueError("the Git tree contains a link, submodule, or unsupported file")
        path = safe_path(path)
        parts = path.split("/")
        folded = path.casefold()
        if folded in names or folded in dirs:
            raise ValueError("the source has names that can collide on Windows")
        for i in range(1, len(parts)):
            raw = "/".join(parts[:i])
            key = raw.casefold()
            if key in names or actual_prefixes.setdefault(key, raw) != raw:
                raise ValueError("the source has folder names that can collide on Windows")
            dirs.add(key)
        names.add(folded)
        byte_count += int(size)
        if byte_count > BYTE_LIMIT:
            raise ValueError("the source tree exceeds the 256 MiB file limit")
    return len(names), byte_count


def find_collision(root, branch, destination):
    if os.path.lexists(destination):
        raise ValueError("a file or folder already uses the task path")
    refs = git_value(root, ["for-each-ref", "--format=%(refname)", "refs/heads"], limit=256 * 1024)
    want = ("refs/heads/" + branch).casefold()
    for name in refs.splitlines():
        name = name.casefold()
        if name == want or name.startswith(want + "/") or want.startswith(name + "/"):
            raise ValueError("a local branch already uses this task name or its parent")
    rows = git(root, ["worktree", "list", "--porcelain", "-z"])[0].split(b"\0")
    for row in rows:
        if row.startswith(b"worktree "):
            other = Path(utf8(row[9:])).resolve()
            if (destination == other or other in destination.parents
                    or destination in other.parents):
                raise ValueError("the task path overlaps an existing Git work area")


def plan(args):
    root = read_root(args.repo)
    work_root = real_path(args.work_root, directory=True)
    if not TASK.fullmatch(args.task) or WINDOWS_DEVICE.match(args.task):
        raise ValueError("use a task name with lowercase letters, digits, and hyphens")
    if (root == work_root or root in work_root.parents or work_root in root.parents):
        raise ValueError("choose a task folder separate from the project folder")
    _, has_repo = git(work_root, ["rev-parse", "--git-dir"], codes=(0, 128))
    if has_repo == 0:
        raise ValueError("the task folder is inside a Git repository")
    target = work_root / args.task
    branch = "toolbox/" + args.task
    sha = revision(root, args.base)
    find_collision(root, branch, target)
    check_filters(root)
    count, size = check_tree(root, sha)
    if shutil.disk_usage(work_root).free < size + 64 * 1024 * 1024:
        raise ValueError("not enough free space for a separate Git work area")
    fields = {"schema": 1, "repository": str(root), "base_commit": sha, "branch": branch,
              "work_area": str(target), "file_count": count, "source_bytes": size}
    receipt = hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=True,
                                       separators=(",", ":")).encode("ascii")).hexdigest()
    fields["plan_sha256"] = receipt
    fields.update(status="planned", pushed=False, pull_request_created=False)
    if args.create:
        if args.approve_sha256 != receipt:
            raise ValueError("the approved plan hash does not match; nothing was created")
        find_collision(root, branch, target)
        check_filters(root)
        try:
            git(root, ["worktree", "add", "--no-track", "-b", branch, "--", str(target), sha],
                timeout=90)
        except ValueError as exc:
            raise ValueError(f"{exc}. Check the planned branch and folder before retrying") from None
        actual = read_root(target)
        if (git_value(actual, ["branch", "--show-current"]) != branch
                or revision(actual, "HEAD") != sha):
            raise ValueError("the created area did not match the plan; no automatic cleanup ran")
        fields["status"] = "created"
    elif args.approve_sha256:
        raise ValueError("use --approve-sha256 only with --create")
    return fields


def draft(args):
    root = read_root(args.repo)
    branch = git_value(root, ["branch", "--show-current"])
    if not branch.startswith("toolbox/") or not TASK.fullmatch(branch[8:]):
        raise ValueError("review notes require a Toolbox task branch")
    if (not args.title.strip() or len(args.title) > 100
            or any(ord(c) < 32 or ord(c) == 127 for c in args.title)):
        raise ValueError("use a title of 1 to 100 characters on one line")
    base = revision(root, args.base)
    head = revision(root, "HEAD")
    _, related = git(root, ["merge-base", "--is-ancestor", base, head], codes=(0, 1))
    if related != 0:
        raise ValueError("the selected base is not part of this branch history")
    rows = git(root, ["diff", "--name-status", "-z", "--no-renames", "--no-ext-diff",
                      "--no-textconv", base, head, "--"])[0].split(b"\0")[:-1]
    if len(rows) % 2:
        raise ValueError("Git returned an unexpected file list")
    files = [{"status": utf8(rows[i]), "path": safe_path(utf8(rows[i + 1]))}
             for i in range(0, min(len(rows), 200), 2)]
    for row in files:
        if row["status"] not in {"A", "D", "M", "T"}:
            raise ValueError("Git returned an unsupported file status")
    lines = "\n".join(f"    {r['status']}: {r['path']}" for r in files)
    notes = ("## What changed\n\n" + (lines if files else "No committed file changes.") +
             "\n\n## Checks\n\nNot recorded by this tool.\n")
    return {"schema": 1, "status": "local_draft", "title": args.title, "branch": branch,
            "base_commit": base, "head_commit": head, "files": files, "file_count": len(rows) // 2,
            "list_truncated": len(rows) > 200, "includes_uncommitted_changes": False,
            "body_markdown": notes, "pushed": False, "pull_request_created": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("prepare", help="preview or create a separate local Git work area")
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--base", default="HEAD")
    p.add_argument("--create", action="store_true")
    p.add_argument("--approve-sha256")
    q = sub.add_parser("draft", help="make local review notes from committed file changes")
    q.add_argument("--repo", type=Path, required=True)
    q.add_argument("--base", required=True)
    q.add_argument("--title", required=True)
    args = parser.parse_args(argv)
    try:
        result = plan(args) if args.action == "prepare" else draft(args)
        print(json.dumps(result, ensure_ascii=True))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"schema": 1, "status": "refused", "reason": str(exc),
                          "pushed": False, "pull_request_created": False}, ensure_ascii=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
