"""Version, file pins and private audit records for approved Toolbox commands."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
import uuid

VERSION = "0.14.1"
HEX = re.compile(r"[0-9a-f]{64}\Z")
NAME = re.compile(r"[a-z][a-z0-9-]{0,47}\Z")
CONTEXT = "TOOLBOX_INVOCATION_AUDIT"
LOCK_CONTEXT = "TOOLBOX_PIN_FILE"
BASE_ROUTES = ("status", "path", "gate", "headroom", "handoff", "publish-check", "portable-check")
FILE_LIMIT = 512 * 1024 * 1024


STANDARD = frozenset("""
SYSTEMROOT WINDIR SYSTEMDRIVE PATH PATHEXT COMSPEC PROGRAMFILES PROGRAMFILES(X86)
PROGRAMW6432 PROGRAMDATA PUBLIC USERPROFILE LOCALAPPDATA APPDATA HOMEDRIVE HOMEPATH
USERNAME USER TEMP TMP TMPDIR HOME LANG LC_ALL LC_CTYPE TZ PROCESSOR_ARCHITECTURE
NUMBER_OF_PROCESSORS JAVA_HOME ANDROID_HOME ANDROID_SDK_ROOT DOTNET_ROOT
CMAKE_PREFIX_PATH CARGO_HOME RUSTUP_HOME VIRTUAL_ENV VCPKG_ROOT
""".split())


def clean_environment(parent=None):
    """Copy ordinary OS and build settings only. No credential lookup."""
    parent = os.environ if parent is None else parent
    return {key: value for key, value in parent.items()
            if key.upper() in STANDARD and type(value) is str and "\0" not in value}


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def real_path(raw, *, directory=False):
    path = Path(raw)
    if not path.is_absolute() or ".." in path.parts or (os.name == "nt" and (
            path.drive.startswith("\\\\") or ":" in str(path)[2:])):
        raise ValueError("expected an absolute local path")
    for part in (path, *path.parents):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("links and reparse points are not permitted")
    info = path.stat()
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise ValueError("incorrect file type")
    return path


def digest_file(path):
    with path.open("rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > FILE_LIMIT:
            raise ValueError("tool file exceeds the hash limit or is not a regular file")
        sha = hashlib.sha256()
        read = 0
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            read += len(chunk)
            if read > FILE_LIMIT:
                raise ValueError("tool file grew beyond the hash limit")
            sha.update(chunk)
        after = os.fstat(stream.fileno())
    if (read != before.st_size or before.st_size != after.st_size
            or before.st_mtime_ns != after.st_mtime_ns):
        raise ValueError("file changed during verification")
    return sha.hexdigest()


def decode_lock(path):
    with real_path(path).open("rb") as stream:
        raw = stream.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        raise ValueError("tool lock is too large")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key in tool lock")
            result[key] = value
        return result

    cfg = json.loads(raw, object_pairs_hook=unique)
    if (type(cfg) is not dict or set(cfg) != {"schema", "version", "python", "tools", "child_pins"}
            or type(cfg["schema"]) is not int or cfg["schema"] != 1 or cfg["version"] != VERSION
            or type(cfg["tools"]) is not dict or not 1 <= len(cfg["tools"]) <= 48
            or type(cfg["child_pins"]) is not list or len(cfg["child_pins"]) > 72):
        raise ValueError("unsupported tool lock")
    return cfg


def check_pin(row):
    if (type(row) is not dict or set(row) != {"path", "sha256"} or type(row["path"]) is not str
            or type(row["sha256"]) is not str or not HEX.fullmatch(row["sha256"])):
        raise ValueError("invalid tool pin")
    path = real_path(row["path"])
    if digest_file(path) != row["sha256"]:
        raise ValueError(f"file hash does not match its pin: {path.name}")
    return path


def verify_tool(cfg, name):
    spec = cfg["tools"].get(name)
    if (not NAME.fullmatch(name) or type(spec) is not dict
            or set(spec) != {"kind", "entry", "requires", "uses_prompt_audit"}
            or spec["kind"] not in {"python", "native", "pwsh"} or type(spec["requires"]) is not list
            or len(spec["requires"]) > 24 or type(spec["uses_prompt_audit"]) is not bool):
        raise ValueError("unknown or invalid Toolbox tool")
    python = check_pin(cfg["python"])
    if python.resolve() != Path(sys.executable).resolve():
        raise ValueError("Toolbox ran with a different Python interpreter")
    entry = check_pin(spec["entry"])
    for pin in spec["requires"]:
        check_pin(pin)
    ext = entry.suffix.lower()
    if spec["kind"] == "python" and ext == ".py":
        return [str(python), "-E", "-s", "-B", "-X", "utf8", str(entry)], spec["uses_prompt_audit"]
    if spec["kind"] == "native" and ((os.name == "nt" and ext == ".exe")
                                     or (os.name != "nt" and ext not in {".bat", ".cmd", ".sh"})):
        return [str(entry)], spec["uses_prompt_audit"]
    if spec["kind"] == "pwsh" and os.name == "nt" and ext == ".ps1" and spec["requires"]:
        shell = check_pin(spec["requires"][0])
        if shell.name.lower() != "pwsh.exe":
            raise ValueError("PowerShell tool lacks a pinned interpreter")
        return [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(entry)], spec["uses_prompt_audit"]
    raise ValueError("tool entry type does not match the lock")


def write_event(path, event):
    """Write a bounded JSON record without exposing a partial record."""
    raw = (json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")
    if len(raw) > 192 * 1024:
        raise ValueError("audit record exceeds the size limit")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".event-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def command_digest(argv):
    return hashlib.sha256(json.dumps([str(v) for v in argv], ensure_ascii=True).encode("ascii")).hexdigest()


@contextmanager
def audited_external(argv, *, cwd=None):
    """Verify and audit a known child. The caller records its result."""
    tracked = {"status": "refused", "exit_code": 2}
    current = os.environ.get(CONTEXT)
    if not current:
        yield tracked
        return
    lock_path = os.environ.get(LOCK_CONTEXT)
    if not lock_path:
        raise ValueError("the Toolbox child has no tool lock")
    root = real_path(current, directory=True)
    cfg = decode_lock(lock_path)
    program = Path(argv[0])
    selected = [program]
    python = Path(cfg["python"]["path"])
    if program == python:
        parts = [str(v) for v in argv[1:]]
        scripts = [Path(v) for v in parts if Path(v).is_absolute() and Path(v).suffix.lower() == ".py"]
        if "-m" in parts:
            at = parts.index("-m")
            modules = {"portableprofiles", "portableproof"}
            if not cwd or at + 1 >= len(parts) or parts[at + 1] not in modules or scripts:
                raise ValueError("only a pinned portable verification module is permitted")
            selected.extend(Path(cwd) / parts[at + 1] / name for name in
                            ("__init__.py", "__main__.py", "cli.py", "core.py"))
        elif scripts:
            selected.append(scripts[0])
        else:
            raise ValueError("an audited Python child must name a pinned script")
    pins = {os.path.normcase(str(Path(row["path"]))): row for row in [cfg["python"], *cfg["child_pins"]]}
    audit_id = "child-" + uuid.uuid4().hex
    start = time.monotonic()
    write_event(root / (audit_id + "-start.json"), {"kind": "child-start", "at": timestamp(),
                "program": program.name, "arguments_sha256": command_digest(argv[1:])})
    try:
        for path in selected:
            pin = pins.get(os.path.normcase(str(path)))
            if pin is None:
                raise ValueError("child is not in the reviewed pin list")
            check_pin(pin)
        tracked["status"] = "started"
        yield tracked
    finally:
        write_event(root / (audit_id + "-finish.json"), {"kind": "child-finish", "at": timestamp(),
                    **tracked, "elapsed_ms": round((time.monotonic() - start) * 1000)})


def audited_child(argv, *, cwd=None):
    """Run one pinned child of the Toolbox broker."""
    with audited_external(argv, cwd=cwd) as event:
        result = subprocess.run([str(v) for v in argv], cwd=cwd, stdin=subprocess.DEVNULL,
                                check=False).returncode
        event.update(status="finished", exit_code=result)
        return result



def run(args):
    private = real_path(args.audit_root, directory=True)
    job = private / ("run-" + uuid.uuid4().hex)
    job.mkdir(mode=0o700)
    tail = list(args.arguments)
    if tail and tail[0] == "--":
        tail.pop(0)
    args_hash = command_digest(tail)
    started = time.monotonic()
    result = 2
    state = "refused"
    write_event(job / "start.json", {"kind": "tool-start", "tool": args.tool, "at": timestamp(),
                                    "version": VERSION, "arguments_sha256": args_hash})
    try:
        cfg = decode_lock(args.lock)
        command, prompt_audit = verify_tool(cfg, args.tool)
        env = clean_environment()
        if prompt_audit:
            # The dedicated helper fails closed if it cannot save an audit record.
            env["TOOLBOX_REQUIRE_PROMPT_AUDIT"] = "1"
        env.update(TOOLBOX_INVOCATION_AUDIT=str(job), TOOLBOX_PIN_FILE=str(args.lock))
        state = "started"
        # Only these built-in workers have a no-child-process contract.
        timeouts = {"run-plan": 30, "release-plan": 45, "repro": 20,
                    "find": 10, "fixture-provenance": 20}
        try:
            result = subprocess.run([*command, *tail], env=env, stdin=subprocess.DEVNULL,
                                    check=False, timeout=timeouts.get(args.tool)).returncode
        except subprocess.TimeoutExpired:
            state, result = "timed_out", 124
            print("Toolbox: the task reached its time limit", file=sys.stderr)
            return result
        state = "finished"
        return result
    finally:
        write_event(job / "finish.json", {"kind": "tool-finish", "at": timestamp(), "status": state,
                                           "exit_code": result, "elapsed_ms": round((time.monotonic() - started) * 1000)})


def describe_commands(cfg, *, text=False):
    """List registered front-door names without revealing paths or starting tools."""
    names = sorted(cfg["tools"])
    if any(not NAME.fullmatch(name) for name in names):
        raise ValueError("invalid registered Toolbox tool name")
    pinned = [name for name in names if name != "local-toolbox"]
    notes = "Registered commands only. Use ready to check files and pins."
    if text:
        print(f"Toolbox {VERSION} commands")
        print("Base: " + ", ".join(BASE_ROUTES))
        print("Pinned: " + ", ".join(pinned))
        print("Use <command> --help for options. " + notes)
    else:
        print(json.dumps({"schema": 1, "version": VERSION, "base": BASE_ROUTES,
                          "pinned": pinned, "verified_readiness": False, "note": notes}))
    return 0

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"Toolbox {VERSION}")
    sub = parser.add_subparsers(dest="action", required=True)
    verify = sub.add_parser("verify", help="check pinned files without running tools")
    verify.add_argument("--lock", type=Path, required=True)
    commands = sub.add_parser("commands", help="list registered commands without starting tools")
    commands.add_argument("--lock", type=Path, required=True)
    commands.add_argument("--text", action="store_true")
    invoke = sub.add_parser("invoke", help="audit and run a pinned tool")
    invoke.add_argument("--lock", type=Path, required=True)
    invoke.add_argument("--audit-root", type=Path, required=True)
    invoke.add_argument("tool")
    invoke.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.action == "invoke":
            if not NAME.fullmatch(args.tool):
                raise ValueError("invalid Toolbox tool name")
            return run(args)
        cfg = decode_lock(args.lock)
        if args.action == "commands":
            return describe_commands(cfg, text=args.text)
        for name in sorted(cfg["tools"]):
            verify_tool(cfg, name)
        for row in cfg["child_pins"]:
            check_pin(row)
        print(json.dumps({"schema": 1, "version": VERSION, "verified_tools": len(cfg["tools"]),
                          "verified_child_pins": len(cfg["child_pins"])}))
        return 0
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
        print(f"Toolbox: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
