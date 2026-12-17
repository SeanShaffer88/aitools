"""Coordinate reviewed local checks without a shell or implicit execution."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
from toolbox_run_control import audited_child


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
    return audited_child(argv, cwd=cwd)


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


MIB = 1024**2


class PerformanceInformation(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32)] + [
        (field, ctypes.c_size_t) for field in (
            "commit_total", "commit_limit", "commit_peak", "physical_total",
            "physical_available", "system_cache", "kernel_total", "kernel_paged",
            "kernel_nonpaged", "page_size",
        )
    ] + [(field, ctypes.c_uint32) for field in (
        "handle_count", "process_count", "thread_count",
    )]


def memory_values(record):
    if (not record.page_size or not record.physical_total or not record.commit_limit
            or record.physical_available > record.physical_total):
        return None
    page = record.page_size
    return {
        "ram_available_bytes": record.physical_available * page,
        "ram_total_bytes": record.physical_total * page,
        "commit_used_bytes": record.commit_total * page,
        "commit_limit_bytes": record.commit_limit * page,
        "commit_headroom_bytes": max(0, record.commit_limit - record.commit_total) * page,
    }


def read_windows_memory():
    if sys.platform != "win32":
        return None
    # Read system-wide page counts from the system DLL, not a per-process
    # page-file counter. Restrict DLL lookup to System32.
    try:
        get_info = ctypes.WinDLL("kernel32.dll", winmode=0x800).K32GetPerformanceInfo
        get_info.argtypes = (ctypes.POINTER(PerformanceInformation), ctypes.c_uint32)
        get_info.restype = ctypes.c_int
        record = PerformanceInformation()
        record.cb = ctypes.sizeof(record)
        if get_info(ctypes.byref(record), record.cb):
            return memory_values(record)
    except (OSError, AttributeError):
        pass
    return None


def memory_headroom(args):
    sample = read_windows_memory()
    checks = {}
    for key, value, minimum in (
        ("ram", "ram_available_bytes", args.min_ram_mib),
        ("commit", "commit_headroom_bytes", args.min_commit_mib),
    ):
        if minimum is not None:
            checks[key] = {
                "minimum_mib": minimum,
                "meets_floor": None if sample is None else sample[value] >= minimum * MIB,
            }
    if sample is None:
        recommendation = "No Windows memory sample is available. Do not assume the job fits."
    elif any(not c["meets_floor"] for c in checks.values()):
        recommendation = "Wait for a heavy job to finish, run fewer workers, or use a smaller local model."
    else:
        recommendation = "This is a snapshot only. Recheck before a heavy job. No memory is reserved."
    result = {
        "schema": 1,
        "source": "windows-get-performance-info" if sample is not None else None,
        "memory": sample,
        "vram": {"status": "unknown", "reason": "No GPU workload was measured."},
        "checks": checks,
        "recommendation": recommendation,
    }
    if args.text:
        if sample is None:
            print("Windows memory: Unknown.")
        else:
            print(f"RAM: {sample['ram_available_bytes'] // MIB:,} MiB available of "
                  f"{sample['ram_total_bytes'] // MIB:,} MiB.")
            print(f"Windows commit: {sample['commit_headroom_bytes'] // MIB:,} MiB left "
                  f"before the current limit.")
        print("VRAM: Unknown. No GPU workload was measured.")
        for key, check in checks.items():
            label = "Unknown" if check["meets_floor"] is None else (
                "Meets floor" if check["meets_floor"] else "Below floor")
            print(f"{key.upper()}: {label} ({check['minimum_mib']:,} MiB requested).")
        print(recommendation)
    else:
        print(json.dumps(result, sort_keys=True))
    return 0 if sample is not None and all(c["meets_floor"] for c in checks.values()) else 1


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
    headroom.add_argument("profile", choices=("status", "build", "vm", "android", "docker", "memory"))
    headroom.add_argument("--min-ram-mib", type=int, help="physical RAM floor for memory only")
    headroom.add_argument("--min-commit-mib", type=int, help="Windows commit floor for memory only")
    headroom.add_argument("--text", action="store_true", help="readable output for memory only")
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
            floors = (args.min_ram_mib, args.min_commit_mib)
            if args.profile == "memory":
                if any(value is not None and not 1 <= value <= 1048576 for value in floors):
                    parser.error("memory floors must be between 1 and 1048576 MiB")
                return memory_headroom(args)
            if args.text or any(value is not None for value in floors):
                parser.error("memory floors and --text are only for headroom memory")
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
