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



# Windows 11 x64 DXGI 1.1 adapter descriptors. Do not use the legacy WMI
# AdapterRAM field: that field is 32-bit and cannot report modern capacity.
class DxgiAdapterDescription(ctypes.Structure):
    _fields_ = [
        ("description", ctypes.c_wchar * 128),
        ("vendor_id", ctypes.c_uint32), ("device_id", ctypes.c_uint32),
        ("subsys_id", ctypes.c_uint32), ("revision", ctypes.c_uint32),
        ("dedicated_video_memory", ctypes.c_size_t),
        ("dedicated_system_memory", ctypes.c_size_t),
        ("shared_system_memory", ctypes.c_size_t),
        ("luid_low", ctypes.c_uint32), ("luid_high", ctypes.c_int32),
        ("flags", ctypes.c_uint32),
    ]


class PdhMemoryItem(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_wchar_p), ("status", ctypes.c_uint32),
        ("value", ctypes.c_int64),  # PDH_FMT_COUNTERVALUE union, PDH_FMT_LARGE
    ]


GPU_INSTANCE = re.compile(
    r"luid_0x([0-9a-f]{8})_0x([0-9a-f]{8})_phys_([0-9]{1,5})(#[0-9]+)?", re.I)
PDH_VALID_VALUE = (0, 1)  # PDH_CSTATUS_VALID_DATA, PDH_CSTATUS_NEW_DATA


def dxgi_method(interface, index, result, *args):
    table = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(result, ctypes.c_void_p, *args)(table[index])


def read_dxgi_adapters():
    # IDXGIFactory1 and IDXGIAdapter1 method slots come from the Windows SDK.
    from uuid import UUID
    get_factory = ctypes.WinDLL("dxgi.dll", winmode=0x800).CreateDXGIFactory1
    get_factory.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
    get_factory.restype = ctypes.c_int32
    iid = ctypes.create_string_buffer(UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le, 16)
    factory = ctypes.c_void_p()
    if get_factory(iid, ctypes.byref(factory)) != 0 or not factory.value:
        return None
    records = []
    try:
        enumerate_adapter = dxgi_method(factory, 12, ctypes.c_int32, ctypes.c_uint32,
                                        ctypes.POINTER(ctypes.c_void_p))
        for index in range(65):
            adapter = ctypes.c_void_p()
            status = enumerate_adapter(factory, index, ctypes.byref(adapter))
            if (status & 0xffffffff) == 0x887a0002:  # DXGI_ERROR_NOT_FOUND
                return records
            if status != 0 or not adapter.value:
                return None
            try:
                if index == 64:
                    return None
                description = DxgiAdapterDescription()
                get_description = dxgi_method(
                    adapter, 10, ctypes.c_int32, ctypes.POINTER(DxgiAdapterDescription))
                if get_description(adapter, ctypes.byref(description)) != 0:
                    return None
                if description.flags & 3:  # DXGI_ADAPTER_FLAG_REMOTE or _SOFTWARE
                    continue
                records.append({
                    "name": "".join(c if c.isprintable() and (ord(c) < 127 or c.isalnum())
                                    else "?" for c in description.description).strip() or "Unnamed adapter",
                    "luid": (description.luid_high & 0xffffffff, description.luid_low),
                    "dedicated_capacity_bytes": description.dedicated_video_memory,
                })
            finally:
                dxgi_method(adapter, 2, ctypes.c_uint32)(adapter)  # Release
    finally:
        dxgi_method(factory, 2, ctypes.c_uint32)(factory)  # Release
    return None


def single_node_counter_values(items):
    instances = {}
    for label, status, value in items:
        match = GPU_INSTANCE.fullmatch(label or "")
        if match is None:
            continue
        high, low, physical, duplicate = match.groups()
        nodes = instances.setdefault((int(high, 16), int(low, 16)), {})
        node = int(physical)
        # Duplicate/linked nodes are ambiguous. Do not sum or pick one.
        nodes[node] = (value if not duplicate and node not in nodes and status in PDH_VALID_VALUE
                       and value >= 0 else None)
    return {luid: nodes[0] for luid, nodes in instances.items()
            if len(nodes) == 1 and 0 in nodes}


def read_gpu_usage():
    pdh = ctypes.WinDLL("pdh.dll", winmode=0x800)
    pointer, uint = ctypes.c_void_p, ctypes.c_uint32

    def bind(name, *types):
        proc = getattr(pdh, name)
        proc.argtypes, proc.restype = types, uint
        return proc

    open_query = bind("PdhOpenQueryW", ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(pointer))
    add = bind("PdhAddEnglishCounterW", pointer, ctypes.c_wchar_p, ctypes.c_size_t,
               ctypes.POINTER(pointer))
    collect = bind("PdhCollectQueryData", pointer)
    get = bind("PdhGetFormattedCounterArrayW", pointer, uint, ctypes.POINTER(uint),
               ctypes.POINTER(uint), pointer)
    close = bind("PdhCloseQuery", pointer)
    query = pointer()
    counters = []
    if open_query(None, 0, ctypes.byref(query)) != 0:
        return {}, {}
    try:
        # Keep each wildcard as one counter and use the array API for its
        # instances. No localized names or user-provided counter paths.
        for name in ("Dedicated Usage", "Shared Usage"):
            handle = pointer()
            status = add(query, rf"\GPU Adapter Memory(*)\{name}", 0, ctypes.byref(handle))
            counters.append(handle if status == 0 else None)
        if not any(counters) or collect(query) != 0:
            return {}, {}

        def snapshot(handle):
            if handle is None:
                return {}
            size, count = uint(), uint()
            fmt = 0x00100400  # PDH_FMT_NOSCALE | PDH_FMT_LARGE
            if (get(handle, fmt, ctypes.byref(size), ctypes.byref(count), None) != 0x800007d2
                    or not 0 < size.value <= 256 * 1024):
                return {}
            buf = ctypes.create_string_buffer(size.value)
            if (get(handle, fmt, ctypes.byref(size), ctypes.byref(count), buf) != 0
                    or not 0 < count.value <= 256
                    or count.value * ctypes.sizeof(PdhMemoryItem) > len(buf)):
                return {}
            rows = (PdhMemoryItem * count.value).from_buffer(buf)
            return single_node_counter_values((row.name, row.status, row.value) for row in rows)

        return tuple(snapshot(handle) for handle in counters)
    finally:
        close(query)


def gpu_report(adapters, dedicated, shared):
    rows = []
    for adapter in adapters or []:
        luid = adapter["luid"]
        rows.append({
            "name": adapter["name"],
            "dedicated_capacity_bytes": adapter["dedicated_capacity_bytes"],
            "dedicated_used_bytes": dedicated.get(luid),
            "shared_used_bytes": shared.get(luid),
        })
    measured = sum(row["dedicated_used_bytes"] is not None for row in rows)
    status = "unknown" if not measured else "measured" if measured == len(rows) else "partial"
    return {
        "status": status,
        "reason": {
            "unknown": "No matching adapter-wide dedicated usage counter was available.",
            "partial": "Dedicated usage was not available for every adapter.",
            "measured": None,
        }[status],
        "capacity_source": "dxgi-adapter-desc1" if rows else None,
        "usage_source": "windows-pdh-gpu-adapter-memory" if any(
            r["dedicated_used_bytes"] is not None or r["shared_used_bytes"] is not None for r in rows) else None,
        "workload_budget_bytes": None,
        "adapters": rows,
    }


def read_windows_gpu():
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        return gpu_report(None, {}, {})
    try:
        adapters = read_dxgi_adapters()
    except (AttributeError, OSError):
        adapters = None
    dedicated, shared = {}, {}
    if adapters:
        try:
            dedicated, shared = read_gpu_usage()
        except (AttributeError, OSError):
            pass
    return gpu_report(adapters, dedicated, shared)


def print_gpu_report(report):
    if not report["adapters"]:
        print("VRAM: Unknown. " + report["reason"])
    for adapter in report["adapters"]:
        cap = adapter["dedicated_capacity_bytes"] // MIB
        used = adapter["dedicated_used_bytes"]
        shared = adapter["shared_used_bytes"]
        usage_text = "Unknown" if used is None else f"{used // MIB:,} MiB"
        shared_text = "Unknown" if shared is None else f"{shared // MIB:,} MiB"
        name = adapter["name"].encode("ascii", "backslashreplace").decode("ascii")
        print(f"GPU {name}: {cap:,} MiB dedicated capacity; {usage_text} dedicated in use; "
              f"{shared_text} shared in use.")
    print("GPU workload budget: Unknown. Adapter use is not the budget for an app.")


def gpu_headroom(args):
    report = read_windows_gpu()
    if args.text:
        print_gpu_report(report)
    else:
        print(json.dumps({"schema": 1, "vram": report}, sort_keys=True))
    return 0 if report["status"] == "measured" else 1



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
        "vram": read_windows_gpu(),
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
        print_gpu_report(result["vram"])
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
    headroom.add_argument("profile", choices=("status", "build", "vm", "android", "docker", "memory", "gpu"))
    headroom.add_argument("--min-ram-mib", type=int, help="physical RAM floor for memory only")
    headroom.add_argument("--min-commit-mib", type=int, help="Windows commit floor for memory only")
    headroom.add_argument("--text", action="store_true", help="readable output for memory or gpu")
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
            if args.profile == "gpu":
                if any(value is not None for value in floors):
                    parser.error("RAM and commit floors are only for headroom memory")
                return gpu_headroom(args)
            if args.text or any(value is not None for value in floors):
                parser.error("memory floors are only for memory; --text is only for memory or gpu")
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
