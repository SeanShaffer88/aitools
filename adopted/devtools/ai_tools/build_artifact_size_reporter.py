"""Attribute export directory or Godot PCK bytes by resource type, scene, and folder."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import struct

from .common import finish, finding
from .godot_project import MAX_PROJECT_FILES

TYPE_BY_SUFFIX = {
    ".png": "textures", ".jpg": "textures", ".jpeg": "textures", ".webp": "textures",
    ".svg": "textures", ".ctex": "textures", ".stex": "textures", ".basis": "textures",
    ".wav": "audio", ".ogg": "audio", ".mp3": "audio", ".flac": "audio", ".opus": "audio",
    ".m4a": "audio", ".aac": "audio", ".tscn": "scenes", ".scn": "scenes",
    ".tres": "resources", ".res": "resources", ".gd": "scripts", ".gdc": "scripts",
    ".cs": "scripts", ".gdshader": "shaders", ".shader": "shaders", ".spv": "shaders",
    ".glb": "models", ".gltf": "models", ".obj": "models", ".fbx": "models",
    ".ttf": "fonts", ".otf": "fonts", ".pck": "packed-container", ".exe": "executable",
    ".dll": "executable", ".so": "executable", ".dylib": "executable",
}
SKIP_DIRS = {".git", ".godot", "node_modules", ".venv", "venv", "__pycache__"}
MAX_PCK_PATH_BYTES = 1024 * 1024


def category(path: Path) -> str:
    suffixes = "".join(path.suffixes).lower()
    if suffixes.endswith(".cs.uid"):
        return "scripts"
    return TYPE_BY_SUFFIX.get(path.suffix.lower(), "other")


def inventory(root: Path, max_files: int) -> list[Path]:
    found = []
    for current, dirs, names in os.walk(root, followlinks=False):
        here = Path(current)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (here / d).is_symlink())
        for name in sorted(names):
            path = here / name
            if path.is_symlink() or not path.is_file():
                continue
            found.append(path)
            if len(found) > max_files:
                raise ValueError(f"artifact tree exceeds {max_files} file limit")
    return found


def _read_exact(stream, length: int) -> bytes:
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("truncated PCK directory")
    return data


def _u32(stream) -> int:
    return struct.unpack("<I", _read_exact(stream, 4))[0]


def _u64(stream) -> int:
    return struct.unpack("<Q", _read_exact(stream, 8))[0]


def parse_pck(path: Path, max_files: int) -> list[dict]:
    """Read the index of standalone PCK v2-v4 files; never extracts or executes payloads."""
    file_size = path.stat().st_size
    with path.open("rb") as stream:
        if _u32(stream) != 0x43504447:  # Little-endian "GDPC".
            raise ValueError("PCK magic header was not found")
        pack_start = 0  # Godot's standalone pack-start offset is the first byte of the magic header.
        version = _u32(stream)
        if version not in {2, 3, 4}:
            raise ValueError(f"unsupported PCK format version {version}")
        _engine_version = (_u32(stream), _u32(stream), _u32(stream))
        pack_flags = _u32(stream)
        file_base = _u64(stream)
        if version in {3, 4}:
            directory_offset = _u64(stream) + pack_start
            if directory_offset < 0 or directory_offset + 4 > file_size:
                raise ValueError("PCK directory offset is outside the file")
            stream.seek(directory_offset)
        else:
            # PCK v2 has sixteen reserved 32-bit words between the header and file count.
            _read_exact(stream, 16 * 4)
        file_count = _u32(stream)
        if file_count > max_files:
            raise ValueError(f"PCK index has {file_count} entries; limit is {max_files}")
        rows = []
        seen = set()
        for _index in range(file_count):
            path_length = _u32(stream)
            if not 1 <= path_length <= MAX_PCK_PATH_BYTES:
                raise ValueError(f"invalid PCK path length {path_length}")
            try:
                internal = _read_exact(stream, path_length).decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("PCK contains a non-UTF-8 resource path") from exc
            internal = internal.replace("\\", "/").removeprefix("res://")
            if internal.startswith("/") or any(part in {"", ".", ".."} for part in internal.split("/")):
                raise ValueError(f"unsafe PCK resource path: {internal!r}")
            if internal in seen:
                raise ValueError(f"duplicate PCK resource path: {internal}")
            seen.add(internal)
            offset = _u64(stream)
            size = _u64(stream)
            _read_exact(stream, 16)  # MD5 is stored by Godot; attribution does not need to hash contents.
            flags = _u32(stream)
            if size > file_size or offset > file_size:
                raise ValueError(f"PCK entry exceeds container bounds: {internal}")
            item = Path(internal)
            folder = item.parent.as_posix() or "."
            rows.append({"path": internal, "sizeBytes": size, "type": category(item),
                         "folder": folder, "containerOffset": offset, "flags": flags})
        # Keep variables consumed to make the deliberately non-extracting interpretation explicit.
        _ = file_base, pack_flags
        return rows


def _validate_budget_fields(value: dict, label: str) -> None:
    if set(value) - {"maxTotalBytes", "byType", "byFolder"}:
        raise ValueError(f"{label} contains unsupported budget fields")
    if "maxTotalBytes" in value and (type(value["maxTotalBytes"]) is not int or value["maxTotalBytes"] < 0):
        raise ValueError(f"{label}.maxTotalBytes must be a nonnegative integer")
    for field in ("byType", "byFolder"):
        rows = value.get(field, {})
        if not isinstance(rows, dict) or any(not isinstance(key, str) or type(limit) is not int or limit < 0
                                             for key, limit in rows.items()):
            raise ValueError(f"{label}.{field} must map strings to nonnegative byte limits")


def read_budget(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
        raise ValueError("budget must be a regular JSON file no larger than 1 MiB")
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict) or value.get("schemaVersion") != 1:
        raise ValueError("budget schemaVersion must be 1")
    if set(value) - {"schemaVersion", "maxTotalBytes", "byType", "byFolder", "platforms"}:
        raise ValueError("budget contains unsupported fields")
    base = {key: value[key] for key in ("maxTotalBytes", "byType", "byFolder") if key in value}
    _validate_budget_fields(base, "budget")
    platforms = value.get("platforms", {})
    if not isinstance(platforms, dict) or any(not isinstance(name, str) or not name or not isinstance(row, dict)
                                              for name, row in platforms.items()):
        raise ValueError("platforms must map platform names to budget objects")
    for name, row in platforms.items():
        _validate_budget_fields(row, f"platforms.{name}")
    return {"base": base, "platforms": platforms}


def select_budget(document: dict, platform: str | None) -> dict:
    profiles = document.get("platforms", {})
    if profiles and not platform:
        raise ValueError("budget defines platform profiles; pass --platform to select one")
    if platform and profiles and platform not in profiles:
        raise ValueError(f"budget has no profile for platform {platform!r}")
    base = document.get("base", {})
    profile = profiles.get(platform, {}) if platform else {}
    selected = {**base, **profile}
    selected["byType"] = {**base.get("byType", {}), **profile.get("byType", {})}
    selected["byFolder"] = {**base.get("byFolder", {}), **profile.get("byFolder", {})}
    return selected


def _aggregate(rows: list[dict]) -> tuple[dict, dict, int]:
    by_type: dict[str, int] = {}
    by_folder: dict[str, int] = {}
    total = 0
    for row in rows:
        size, kind, folder = row["sizeBytes"], row["type"], row["folder"]
        by_type[kind] = by_type.get(kind, 0) + size
        by_folder[folder] = by_folder.get(folder, 0) + size
        total += size
    return by_type, by_folder, total


def _check_budgets(budgets: dict, total: int, by_type: dict, by_folder: dict, label: str) -> list[dict]:
    findings = []
    if "maxTotalBytes" in budgets and total > budgets["maxTotalBytes"]:
        findings.append(finding("TotalSizeBudgetExceeded", label, "error", "export exceeds total byte budget",
                                actualBytes=total, limitBytes=budgets["maxTotalBytes"]))
    for name, limit in budgets.get("byType", {}).items():
        actual = by_type.get(name, 0)
        if actual > limit:
            findings.append(finding("TypeSizeBudgetExceeded", name, "error", f"{name} exceeds byte budget",
                                    actualBytes=actual, limitBytes=limit))
    for name, limit in budgets.get("byFolder", {}).items():
        actual = by_folder.get(name, 0)
        if actual > limit:
            findings.append(finding("FolderSizeBudgetExceeded", name, "error", f"{name} exceeds byte budget",
                                    actualBytes=actual, limitBytes=limit))
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path, help="export directory, a standalone Godot .pck, or a single file")
    parser.add_argument("--budget", type=Path, help="optional schemaVersion 1 JSON byte budget")
    parser.add_argument("--platform", help="select a named profile from budget.platforms (for example windows-x64)")
    parser.add_argument("--largest", type=int, default=20, help="number of largest files to report")
    parser.add_argument("--max-files", type=int, default=MAX_PROJECT_FILES)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.largest <= 500 or not 1 <= args.max_files <= 50_000:
            raise ValueError("--largest must be 1..500 and max-files 1..50000")
        raw = args.artifact
        if raw.is_symlink():
            raise ValueError("artifact path must not be a symlink")
        root = raw.resolve(strict=True)
        budget_document = read_budget(args.budget) if args.budget else {"base": {}, "platforms": {}}
        budgets = select_budget(budget_document, args.platform)
        findings = []
        opaque = False
        if root.is_dir():
            files = inventory(root, args.max_files)
            if not files:
                raise ValueError("export directory contains no regular files")
            rows = []
            for path in files:
                rel = path.relative_to(root).as_posix()
                rows.append({"path": rel, "sizeBytes": path.stat().st_size, "type": category(path),
                             "folder": path.parent.relative_to(root).as_posix() or "."})
            by_type, by_folder, total = _aggregate(rows)
            attributed = total
            container_overhead = 0
        elif root.is_file():
            total = root.stat().st_size
            if root.suffix.lower() == ".pck":
                try:
                    rows = parse_pck(root, args.max_files)
                    by_type, by_folder, attributed = _aggregate(rows)
                    container_overhead = max(0, total - attributed)
                    if container_overhead:
                        by_type["container-overhead"] = container_overhead
                        by_folder["."] = by_folder.get(".", 0) + container_overhead
                    if attributed > total:
                        findings.append(finding("PackAttributionExceedsContainer", root.name, "warning",
                                                "sum of indexed PCK entry sizes exceeds physical container size",
                                                entryBytes=attributed, containerBytes=total))
                except (OSError, ValueError, struct.error) as exc:
                    rows = [{"path": root.name, "sizeBytes": total, "type": "packed-container", "folder": "."}]
                    by_type, by_folder, attributed = _aggregate(rows)
                    container_overhead = 0
                    opaque = True
                    findings.append(finding("OpaquePackFile", root.name, "info",
                                            "PCK index could not be safely parsed; reporting whole-container size only",
                                            reason=str(exc)))
            else:
                rows = [{"path": root.name, "sizeBytes": total, "type": category(root), "folder": "."}]
                by_type, by_folder, attributed = _aggregate(rows)
                container_overhead = 0
        else:
            raise ValueError("artifact must be a regular file or directory")
        findings.extend(_check_budgets(budgets, total, by_type, by_folder, str(root)))
        rows.sort(key=lambda row: (-row["sizeBytes"], row["path"].casefold()))
        return finish("BuildArtifactSizeReporter", findings, args.text, artifact=str(root), platform=args.platform,
                      totalBytes=total,
                      attributedBytes=attributed, containerOverheadBytes=container_overhead,
                      fileCount=len(rows), byType=by_type, byFolder=by_folder,
                      scenes=[row for row in rows if row["type"] == "scenes"],
                      largestFiles=rows[:args.largest], opaqueContainer=opaque,
                      limitations=["PCK mode reads the standalone Godot pack index and attributes indexed file sizes; it does not extract or inspect payload bytes. Encrypted/unknown pack directories are reported as opaque.",
                                   "Export-directory attribution follows file extensions and folders; shared dependencies are counted once at their exported path.",
                                   "Per-scene sizes are serialized scene entries only, not a dependency-ownership estimate."])
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return finish("BuildArtifactSizeReporter", [finding("SetupError", str(args.artifact), "error", str(exc))], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
