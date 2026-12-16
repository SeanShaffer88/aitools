"""Run one local drafting attempt with an explicit file list and a private prompt record."""

import argparse
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path, PurePosixPath
import sys

sys.dont_write_bytecode = True
from toolbox_run_control import (CONTEXT, LOCK_CONTEXT, check_pin,
                                 decode_lock, real_path, timestamp, write_event)


def relative(text):
    if not isinstance(text, str) or not text or len(text) > 240 or "\\" in text or ":" in text:
        raise ValueError("use a short, relative path with forward slashes")
    parts = text.split("/")
    if any(not p or p in {".", ".."} or p.endswith((" ", "."))
           or any(ord(c) < 32 or ord(c) == 127 for c in p) for p in parts):
        raise ValueError("unsafe path in draft request")
    masked = {".git", ".ssh", "secrets", "credentials", ".aws"}
    if (masked.intersection(x.casefold() for x in parts) or parts[-1].casefold().startswith(".env")
            or PurePosixPath(text).suffix.lower() in {".pem", ".key", ".pfx", ".p12"}):
        raise ValueError("sensitive files are excluded from drafts")
    return text


def selected_paths(args):
    root = real_path(args.workspace, directory=True)
    with real_path(args.policy).open("rb") as stream:
        data = stream.read(64 * 1024 + 1)
    if len(data) > 64 * 1024:
        raise ValueError("draft policy exceeds its size limit")
    policy = json.loads(data)
    if (type(policy) is not dict or set(policy) != {"schema", "root", "read"}
            or type(policy["schema"]) is not int or policy["schema"] != 1
            or type(policy["root"]) is not str or type(policy["read"]) is not list
            or not 1 <= len(policy["read"]) <= 64):
        raise ValueError("invalid draft policy")
    if real_path(policy["root"], directory=True) != root:
        raise ValueError("draft policy is for another workspace")
    allowed = {relative(p) for p in policy["read"]}
    if len(allowed) != len(policy["read"]) or len({p.casefold() for p in allowed}) != len(allowed):
        raise ValueError("duplicate or ambiguous policy paths")
    names = [relative(args.file), *(relative(n) for n in args.context)]
    if len(names) > 5 or len({p.casefold() for p in names}) != len(names):
        raise ValueError("select one file and at most four distinct reference files")
    for name in names:
        if name not in allowed:
            raise ValueError("the file is not in this project's draft allow-list")
        path = real_path(root / name)
        if path.stat().st_nlink != 1:
            raise ValueError("hard links are not permitted for drafts")
    if not args.task.strip() or len(args.task.encode()) > 3000:
        raise ValueError("task must contain 1 to 3000 UTF-8 bytes")
    return root, names


def audited_helper(path, audit_dir):
    lock = os.environ.get(LOCK_CONTEXT)
    if not lock or os.environ.get("TOOLBOX_REQUIRE_PROMPT_AUDIT") != "1":
        raise ValueError("run the local draft through the audited Toolbox command")
    cfg = decode_lock(lock)
    if path.name != "dev_helper.py":
        raise ValueError("only the reviewed local draft helper is permitted")
    pin = next((row for row in cfg["child_pins"] if Path(row["path"]) == path), None)
    if not pin:
        raise ValueError("local draft helper is not pinned")
    check_pin(pin)
    spec = importlib.util.spec_from_file_location("reviewed_toolbox_local_draft", path)
    if spec is None or spec.loader is None:
        raise ValueError("local draft helper is not available")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    original_api = module.api
    captured = False

    def api_with_audit(port, route, body=None, timeout=240):
        nonlocal captured
        if route == "/api/version" and body is None:
            return original_api(port, route, body, timeout=timeout)
        if (route != "/api/chat" or type(body) is not dict or captured
                or "tools" in body or type(body.get("messages")) is not list):
            raise ValueError("one local, tool-free draft request is permitted")
        messages = body["messages"]
        if len(messages) != 2 or [entry.get("role") for entry in messages] != ["system", "user"]:
            raise ValueError("unexpected draft prompt shape")
        # This is the public local helper's prompt, never a ChatGPT system prompt.
        serialized = json.dumps(body, ensure_ascii=True).encode("ascii")
        for item in messages:
            content = item.get("content")
            if not isinstance(content, str):
                raise ValueError("invalid draft prompt")
            if re.search(r"(?i)(?:\b(?:api[_-]?key|password|token|secret)\s*[:=]\s*[\"']?[A-Za-z0-9_+/.-]{8,}|"
                         r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{12,})", content):
                write_event(audit_dir / "prompt-refused.json", {"kind": "local-prompt-refused",
                            "at": timestamp(), "request_sha256": hashlib.sha256(serialized).hexdigest(),
                            "reason": "possible credential"})
                raise ValueError("draft prompt contains a possible credential")
        write_event(audit_dir / "prompt.json", {"kind": "local-prompt", "at": timestamp(),
                    "request_sha256": hashlib.sha256(serialized).hexdigest(),
                    "request": body, "destination": "local-loopback"})
        captured = True
        return original_api(port, route, body, timeout=timeout)

    module.api = api_with_audit
    return module


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--policy", required=True, type=Path)
    parser.add_argument("--file", required=True)
    parser.add_argument("--context", action="append", default=[])
    parser.add_argument("--task", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        root, names = selected_paths(args)
        if args.dry_run:
            print(json.dumps({"schema": 1, "status": "plan", "files": names,
                              "model_called": False, "source_modified": False}))
            return 0
        value = os.environ.get(CONTEXT)
        if not value:
            raise ValueError("local drafts require a private audit run")
        helper = audited_helper(real_path(args.runner), real_path(value, directory=True))
        return helper.main(["draft", "--workspace", str(root), "--file", names[0],
                            *[v for name in names[1:] for v in ("--context", name)],
                            "--task", args.task])
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Toolbox local draft: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
