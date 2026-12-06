"""Capture or compare a read-only PATH/toolchain identity lock."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
from typing import Any

from .agent_reports import AgentArgumentParser, agent_error, text_report
from .common import emit

DEFAULT_TOOLS = (
    "git=git", "python=python", "pwsh=pwsh", "dotnet=dotnet", "cmake=cmake",
    "ninja=ninja", "rustc=rustc", "cargo=cargo", "clang=clang", "node=node",
)
MAX_LOCK_BYTES = 2 * 1024 * 1024
MAX_TOOL_BYTES = 1024 * 1024 * 1024
MACHINE_NAMES = {
    0x014C: ("x86", "I386"),
    0x8664: ("x64", "AMD64"),
    0x01C0: ("arm", "ARM"),
    0x01C4: ("arm", "ARMNT"),
    0xAA64: ("arm64", "ARM64"),
}


def _path_entries(path_value: str) -> list[dict[str, Any]]:
    entries = []
    for index, value in enumerate(path_value.split(os.pathsep)):
        raw = value or os.curdir
        normalized = Path(raw).expanduser().resolve(strict=False)
        entries.append({"index": index, "path": str(normalized), "exists": normalized.is_dir()})
    return entries


def pe_architecture(path: Path) -> dict[str, Any]:
    """Read the PE COFF machine field without loading or executing the image."""
    try:
        size = path.stat().st_size
        if size < 64:
            return {"isPe": False, "architecture": None, "machine": None}
        with path.open("rb") as stream:
            dos = stream.read(64)
            if dos[:2] != b"MZ":
                return {"isPe": False, "architecture": None, "machine": None}
            offset = struct.unpack_from("<I", dos, 0x3C)[0]
            if offset > size - 6:
                return {"isPe": False, "architecture": None, "machine": None}
            stream.seek(offset)
            signature = stream.read(6)
            if len(signature) != 6 or signature[:4] != b"PE\0\0":
                return {"isPe": False, "architecture": None, "machine": None}
            value = struct.unpack_from("<H", signature, 4)[0]
    except (OSError, ValueError, struct.error):
        return {"isPe": False, "architecture": None, "machine": None}
    architecture, machine = MACHINE_NAMES.get(value, ("unknown", f"0x{value:04X}"))
    return {"isPe": True, "architecture": architecture, "machine": machine}


def _sha256(path: Path) -> tuple[str, int]:
    size = path.stat().st_size
    if size > MAX_TOOL_BYTES:
        raise ValueError(f"tool exceeds {MAX_TOOL_BYTES} byte hash limit: {path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest(), size


def parse_tools(values: list[str] | None) -> list[tuple[str, str]]:
    raw_values = values or list(DEFAULT_TOOLS)
    result: list[tuple[str, str]] = []
    seen: set[str] = set()
    for value in raw_values:
        name, separator, command = value.partition("=")
        name, command = name.strip(), (command if separator else name).strip()
        if not name or not command or name in seen:
            raise ValueError(f"invalid or duplicate --tool value: {value!r}; use NAME=COMMAND")
        if any(character in name for character in "\r\n\0") or any(character in command for character in "\r\n\0"):
            raise ValueError("tool names and commands must not contain control characters")
        seen.add(name)
        result.append((name, command))
    if not result:
        raise ValueError("at least one tool must be selected")
    return result


def collect_snapshot(tools: list[tuple[str, str]], path_value: str | None = None) -> dict[str, Any]:
    path_value = os.environ.get("PATH", "") if path_value is None else path_value
    directories = _path_entries(path_value)
    search_path = path_value
    records = []
    for name, command in tools:
        resolved = shutil.which(command, path=search_path)
        record: dict[str, Any] = {
            "name": name,
            "command": command,
            "path": None,
            "pathEntryIndex": None,
            "sha256": None,
            "sizeBytes": None,
            "isPe": None,
            "architecture": None,
            "machine": None,
        }
        if resolved:
            path = Path(resolved).resolve(strict=True)
            if not path.is_file():
                raise ValueError(f"resolved tool is not a regular file: {path}")
            digest, size = _sha256(path)
            image = pe_architecture(path)
            parent = os.path.normcase(str(path.parent.resolve(strict=False)))
            entry_index = next((item["index"] for item in directories
                                if os.path.normcase(item["path"]) == parent), None)
            record.update(path=str(path), pathEntryIndex=entry_index, sha256=digest,
                          sizeBytes=size, **image)
        records.append(record)
    return {
        "schemaVersion": 1,
        "kind": "DevTools.ToolchainLock",
        "capturedUtc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "pathEntries": directories,
        "tools": records,
    }


def _read_lock(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError("lock file must not be a symlink")
    if not path.is_file():
        raise ValueError(f"lock file not found: {path}")
    if path.stat().st_size > MAX_LOCK_BYTES:
        raise ValueError(f"lock file exceeds {MAX_LOCK_BYTES} byte limit")
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("schemaVersion") != 1
            or data.get("kind") != "DevTools.ToolchainLock"
            or not isinstance(data.get("pathEntries"), list)
            or not isinstance(data.get("tools"), list)):
        raise ValueError("unsupported or malformed toolchain lock document")

    path_entries = data["pathEntries"]
    tools = data["tools"]
    if len(path_entries) > 4096 or not tools or len(tools) > 256:
        raise ValueError("toolchain lock exceeds path/tool count limits")
    for index, item in enumerate(path_entries):
        if (not isinstance(item, dict) or type(item.get("index")) is not int
                or item["index"] != index or not isinstance(item.get("path"), str)
                or not item["path"] or type(item.get("exists")) is not bool):
            raise ValueError("toolchain lock contains a malformed PATH entry")

    names: set[str] = set()
    identity_fields = ("pathEntryIndex", "sha256", "sizeBytes", "isPe", "architecture", "machine")
    for item in tools:
        if (not isinstance(item, dict) or not isinstance(item.get("name"), str)
                or not item["name"].strip() or not isinstance(item.get("command"), str)
                or not item["command"].strip()):
            raise ValueError("toolchain lock contains a malformed tool record")
        name = item["name"]
        if name in names:
            raise ValueError("toolchain lock contains duplicate tool names")
        names.add(name)
        tool_path = item.get("path")
        if tool_path is not None and (not isinstance(tool_path, str) or not tool_path):
            raise ValueError("toolchain lock contains an invalid executable path")
        index = item.get("pathEntryIndex")
        if index is not None and (type(index) is not int or not 0 <= index < len(path_entries)):
            raise ValueError("toolchain lock contains an invalid PATH entry index")
        digest = item.get("sha256")
        if digest is not None and (not isinstance(digest, str) or len(digest) != 64
                                   or any(char not in "0123456789abcdefABCDEF" for char in digest)):
            raise ValueError("toolchain lock contains an invalid SHA-256 digest")
        size = item.get("sizeBytes")
        if size is not None and (type(size) is not int or size < 0):
            raise ValueError("toolchain lock contains an invalid executable size")
        is_pe = item.get("isPe")
        if is_pe is not None and type(is_pe) is not bool:
            raise ValueError("toolchain lock contains an invalid PE marker")
        for field in ("architecture", "machine"):
            value = item.get(field)
            if value is not None and (not isinstance(value, str) or not value):
                raise ValueError(f"toolchain lock contains an invalid {field}")
        if tool_path is None:
            if any(item.get(field) is not None for field in identity_fields):
                raise ValueError("unresolved tool records must not contain executable identity fields")
        elif (digest is None or size is None or is_pe is None
              or (is_pe and (item.get("architecture") is None or item.get("machine") is None))
              or (not is_pe and (item.get("architecture") is not None or item.get("machine") is not None))):
            raise ValueError("resolved tool records have incomplete executable identity fields")
    return data


def _normalized_path_entries(entries: list[dict[str, Any]]) -> list[tuple[str, bool]]:
    return [(os.path.normcase(item["path"]), item["exists"]) for item in entries]


def compare_snapshots(expected: dict[str, Any], current: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if _normalized_path_entries(expected.get("pathEntries", [])) != _normalized_path_entries(current["pathEntries"]):
        findings.append({
            "code": "PathOrderDrift",
            "severity": "error",
            "path": "PATH",
            "message": "PATH entries or their order differ from the saved toolchain lock.",
            "fix_hint": "Review PATH changes; update the lock only if the new order is intended.",
        })

    before = {item["name"]: item for item in expected.get("tools", [])}
    after = {item["name"]: item for item in current["tools"]}
    for name in sorted(set(before) | set(after)):
        old, new = before.get(name), after.get(name)
        if old is None or new is None:
            findings.append({"code": "ToolSetDrift", "severity": "error", "path": name,
                             "message": "Tool selection differs from the lock.",
                             "fix_hint": "Use the same --tool set or review the lock definition."})
            continue
        fields = ("path", "sha256", "sizeBytes", "architecture", "machine", "pathEntryIndex")
        changed = [field for field in fields if old.get(field) != new.get(field)]
        if changed:
            findings.append({"code": "ToolchainDrift", "severity": "error", "path": name,
                             "message": f"Resolved tool identity changed: {', '.join(changed)}.",
                             "fix_hint": "Verify the selected executable/version, then recapture the lock if intentional.",
                             "changedFields": changed, "before": {field: old.get(field) for field in changed},
                             "after": {field: new.get(field) for field in changed}})
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = AgentArgumentParser(description=__doc__, report_tool="ToolchainLock")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path, help="write a new lock file; existing paths are never overwritten")
    mode.add_argument("--compare", type=Path, help="compare the current environment to an existing lock")
    parser.add_argument("--tool", action="append", metavar="NAME=COMMAND",
                        help="command to resolve and hash; repeat for each tool (defaults to common toolchain commands)")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="emit the standard agent JSON envelope (default)")
    output.add_argument("--text", action="store_true", help="emit a short human-readable summary")
    args = parser.parse_args(argv)

    try:
        if args.capture:
            selected = parse_tools(args.tool)
            snapshot = collect_snapshot(selected)
            destination = args.capture.expanduser().absolute()
            if destination.is_symlink() or destination.exists():
                raise ValueError(f"refusing to overwrite existing lock path: {destination}")
            if not destination.parent.is_dir():
                raise ValueError("lock parent directory must already exist")
            with destination.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(snapshot, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            report = {
                "schemaVersion": 1,
                "tool": "ToolchainLock",
                "valid": True,
                "status": "pass",
                "summary": "Toolchain lock captured.",
                "findings": [],
                "lockPath": str(destination),
                "tools": snapshot["tools"],
                "pathEntries": snapshot["pathEntries"],
                "limitations": [
                    "The lock hashes resolved executables and records PATH order; it does not prove compiler SDK, license, or build correctness.",
                    "PE architecture is reported only for files with a readable PE header; non-PE tools have null architecture.",
                    "Captured local paths can reveal machine configuration; review before sharing.",
                ],
            }
            if args.text:
                print(text_report(report))
            else:
                emit(report)
            return 0

        expected = _read_lock(args.compare)
        selected = parse_tools(args.tool) if args.tool else [
            (item["name"], item["command"]) for item in expected["tools"]
        ]
        current = collect_snapshot(selected)
        findings = compare_snapshots(expected, current)
        report = {
            "schemaVersion": 1,
            "tool": "ToolchainLock",
            "valid": not findings,
            "findings": findings,
            "lockPath": str(args.compare.resolve()),
            "baselineCapturedUtc": expected.get("capturedUtc"),
            "currentTools": current["tools"],
            "pathEntries": current["pathEntries"],
            "limitations": [
                "The lock hashes resolved executables and records PATH order; it does not prove compiler SDK, license, or build correctness.",
                "PE architecture is reported only for files with a readable PE header; non-PE tools have null architecture.",
                "Captured local paths can reveal machine configuration; review before sharing.",
            ],
        }
        if args.text:
            print(text_report(report))
        else:
            emit(report)
        return 2 if findings else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report = agent_error("ToolchainLock", str(exc))
        print(json.dumps(report, ensure_ascii=False, separators=(",", ":")) if not args.text
              else f"ToolchainLock: error: {exc}", file=sys.stdout if args.text else sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
