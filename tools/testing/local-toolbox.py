"""Coordinate reviewed local checks without a shell or implicit execution."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def small_file(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"file exceeds {limit} bytes: {path.name}")
    return data


def load_tools(config):
    doc = json.loads(small_file(config, 65536).decode("utf-8"))
    if type(doc) is not dict or set(doc) != {"schema", "tools"} or type(doc["schema"]) is not int or doc["schema"] != 1:
        raise ValueError("expected Toolbox catalog schema 1")
    entries = doc["tools"]
    if not isinstance(entries, dict) or not 1 <= len(entries) <= 128:
        raise ValueError("expected 1 to 128 named tools")
    tools = {}
    for name, item in entries.items():
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", name) or not isinstance(item, str) or not item:
            raise ValueError("expected a tool name and an absolute path")
        path = Path(item)
        if not path.is_absolute():
            raise ValueError(f"{name}: absolute path required")
        tools[name] = path
    return tools


def tool_path(tools, name, *, program=False):
    path = tools.get(name)
    if path is None or not path.is_file():
        raise ValueError(f"tool is missing: {name}")
    if program and ((sys.platform == "win32" and path.suffix.lower() != ".exe")
                    or path.suffix.lower() in {".bat", ".cmd"}):
        raise ValueError(f"{name}: expected a native executable, not a shell wrapper")
    return path


def call(argv, *, cwd=None):
    return subprocess.run([str(arg) for arg in argv], cwd=cwd,
                          stdin=subprocess.DEVNULL, check=False).returncode


def gate_command(args, tools, parser):
    gate = args.gate.resolve(strict=True)
    if not gate.is_file() or gate.suffix.lower() != ".toml":
        raise ValueError("expected a regular .toml gate file")
    digest = hashlib.sha256(small_file(gate, 1024 * 1024)).hexdigest()
    if args.approve_sha256 is not None and not re.fullmatch(r"[0-9a-fA-F]{64}", args.approve_sha256):
        parser.error("--approve-sha256 requires 64 hexadecimal characters")
    if args.approve_sha256 is not None and args.approve_sha256.lower() != digest:
        raise ValueError("reviewed gate SHA-256 does not match; nothing ran")
    runner = tool_path(tools, "gaterunner", program=True)
    print(f"Gate file SHA-256: {digest}", file=sys.stderr, flush=True)
    command = [runner, "run", gate, "--json"]
    if args.approve_sha256 is None:
        command.append("--dry-run")
    return call(command, cwd=gate.parent)


def publish_check(args, tools):
    root = args.root.resolve(strict=True)
    if not root.is_dir() or not 1 <= len(args.files) <= 64:
        raise ValueError("expected a directory and 1 to 64 explicitly selected files")
    names = []
    for item in args.files:
        path = (root / item).resolve(strict=True)
        if not path.is_file():
            raise ValueError("publishing preflight requires regular files")
        try:
            names.append(path.relative_to(root).as_posix())
        except ValueError:
            raise ValueError("publishing preflight files must be inside the root") from None
    child = tool_path(tools, "publishpilot")
    return call([sys.executable, "-E", "-B", child, "check", "--root", root,
                 "--json", "--", *names], cwd=root)


def portable_check(args, tools):
    profile = args.profile.resolve(strict=True)
    if not profile.is_file() or profile.suffix.lower() not in {".ini", ".json"}:
        raise ValueError("expected a PortableProfiles .ini or .json file")
    root = args.root.resolve(strict=True) if args.root is not None else profile.parent
    if not root.is_dir():
        raise ValueError("portable package root must be a directory")
    package_entry = tool_path(tools, "portableprofiles")
    if package_entry.name != "__main__.py" or package_entry.parent.name != "portableprofiles":
        raise ValueError("portableprofiles must point to its installed module entry")
    command = [sys.executable, "-E", "-B", "-m", "portableprofiles", "check",
               profile, "--root", root, "--format", "json"]
    if args.strict:
        command.append("--strict")
    return call(command, cwd=package_entry.parent.parent)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True, help="trusted local tool catalog")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status", help="list registered files; do not launch them")
    path = sub.add_parser("path", help="resolve one tool by name")
    path.add_argument("name")
    gate = sub.add_parser("gate", help="preview a gate, or run if its reviewed hash matches")
    gate.add_argument("gate", type=Path)
    gate.add_argument("--approve-sha256")
    headroom = sub.add_parser("headroom", help="run Dev Headroom status or a named preflight")
    headroom.add_argument("profile", choices=("status", "build", "vm", "android", "docker"))
    handoff = sub.add_parser("handoff", help="plan or run a bounded evidence adapter")
    handoff.add_argument("request", type=Path)
    handoff.add_argument("--run", action="store_true")
    pub = sub.add_parser("publish-check", help="run PublishPilot offline preflight")
    pub.add_argument("--root", type=Path, required=True)
    pub.add_argument("files", nargs="+", type=Path)
    portable = sub.add_parser("portable-check", help="check a portable launcher profile")
    portable.add_argument("profile", type=Path)
    portable.add_argument("--root", type=Path)
    portable.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv)
    try:
        tools = load_tools(args.config)
        if args.action == "status":
            rows = [{"name": name, "path": str(path), "present": path.is_file()}
                    for name, path in sorted(tools.items())]
            print(json.dumps({"schema": 1, "tools": rows}, sort_keys=True))
            return 0 if all(row["present"] for row in rows) else 1
        if args.action == "path":
            print(tool_path(tools, args.name))
            return 0
        if args.action == "gate":
            return gate_command(args, tools, parser)
        if args.action == "headroom":
            flags = ["status"] if args.profile == "status" else ["preflight", args.profile]
            return call([tool_path(tools, "dev-headroom", program=True), *flags, "--json"])
        if args.action == "publish-check":
            return publish_check(args, tools)
        if args.action == "portable-check":
            return portable_check(args, tools)
        if args.action == "handoff":
            child = tool_path(tools, "local-helper-handoff")
            command = [sys.executable, "-B", child, args.request.resolve(strict=True)]
            if args.run:
                command.append("--run")
            return call(command, cwd=child.parent)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"toolbox: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
