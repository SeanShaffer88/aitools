"""Audit Godot UID sidecars and import-cache references without modifying the project."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import re

from .common import finish, finding, read_text
from .godot_project import UID_RE, parse_packed_string_array, project_root, relpath, resolve_res, walk_project

UID_CACHE_MAX_BYTES = 64 * 1024 * 1024
TEXT_SUFFIXES = {".tscn", ".tres", ".gd", ".cs", ".gdshader", ".shader", ".godot", ".cfg"}


def _text_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def audit(root: Path, max_files: int) -> dict:
    files = walk_project(root, include_cache=True, max_files=max_files)
    findings: list[dict] = []
    uid_to_resources: dict[str, set[str]] = {}
    sidecars = []
    imported_paths: set[str] = set()
    claimed_cache: set[str] = set()

    for path in files:
        rel = relpath(root, path)
        if path.name.endswith(".uid"):
            uid_values = UID_RE.findall(read_text(path, limit=64 * 1024))
            resource = path.with_suffix("")
            resource_rel = relpath(root, resource)
            if not resource.is_file():
                findings.append(finding("StaleUidSidecar", rel, "error",
                                        "UID sidecar has no matching source resource"))
                sidecars.append({"path": rel, "resource": resource_rel, "uid": uid_values[0] if uid_values else None})
            if len(uid_values) != 1:
                findings.append(finding("InvalidUidSidecar", rel, "error",
                                        "UID sidecar must contain exactly one uid:// identifier"))
                continue
            uid_to_resources.setdefault(uid_values[0], set()).add(resource_rel)
            sidecars.append({"path": rel, "resource": resource_rel, "uid": uid_values[0]})
        elif path.suffix.lower() == ".import":
            text = read_text(path)
            relmap = {}
            for line in text.splitlines():
                match = re.match(r"^\s*(uid|source_file|path|dest_files)\s*=\s*(.*?)\s*$", line)
                if match:
                    relmap[match.group(1)] = match.group(2)
            source_value = relmap.get("source_file", "")
            source_uid = UID_RE.search(relmap.get("uid", ""))
            source = path.with_suffix("")
            if source_value.startswith('"') and source_value.endswith('"'):
                source_value = source_value[1:-1]
            if source_value:
                if not source_value.startswith("res://"):
                    findings.append(finding("UnsafeImportSourcePath", rel, "error",
                                            f"import source path is not project-relative: {source_value}"))
                    continue
                try:
                    source = resolve_res(root, source_value, must_exist=False)
                except (OSError, ValueError) as exc:
                    findings.append(finding("UnsafeImportSourcePath", rel, "error", str(exc)))
                    continue
            if not source.is_file():
                findings.append(finding("StaleImportMetadata", rel, "error",
                                        "Import metadata has no matching source asset"))
            source_rel = relpath(root, source)
            if source_uid:
                uid_to_resources.setdefault(source_uid.group(0), set()).add(source_rel)
            destinations = parse_packed_string_array(relmap.get("dest_files", ""))
            simple_path = relmap.get("path", "").strip('"')
            if simple_path:
                destinations.append(simple_path)
            for destination in destinations:
                if not destination.startswith("res://"):
                    findings.append(finding("UnsafeImportCachePath", rel, "error",
                                            f"import cache path is not res:// relative: {destination}"))
                    continue
                try:
                    relative = destination[6:].replace("\\", "/")
                    if any(part in {"", ".", ".."} for part in relative.split("/")):
                        raise ValueError("unsafe path segment")
                    cached = (root / relative).resolve(strict=False)
                    if root not in cached.parents:
                        raise ValueError("cache path escapes project")
                    cache_rel = relpath(root, cached)
                    imported_paths.add(cache_rel)
                    if not cached.is_file():
                        findings.append(finding("MissingImportedCacheFile", rel, "warning",
                                                f"expected imported cache file is absent: {cache_rel}", cachePath=cache_rel))
                    else:
                        claimed_cache.add(cache_rel)
                except (OSError, ValueError) as exc:
                    findings.append(finding("UnsafeImportCachePath", rel, "error", str(exc)))

    for uid, resources in sorted(uid_to_resources.items()):
        if len(resources) > 1:
            findings.append(finding("DuplicateUid", ", ".join(sorted(resources)), "error",
                                    f"UID {uid} is assigned to multiple resources", uid=uid,
                                    resources=sorted(resources)))

    references = 0
    for path in files:
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        rel = relpath(root, path)
        try:
            text = read_text(path)
        except (OSError, ValueError) as exc:
            findings.append(finding("UnreadableUidSource", rel, "info", str(exc)))
            continue
        for uid in UID_RE.findall(text):
            references += 1
            if uid not in uid_to_resources:
                findings.append(finding("UnresolvedUidReference", rel, "error",
                                        f"UID {uid} has no matching sidecar/import record", uid=uid))

    cache_files = [p for p in files if ".godot/imported/" in ("/" + relpath(root, p))]
    quarantine_candidates = []
    for path in cache_files:
        rel = relpath(root, path)
        if rel not in claimed_cache:
            item = {"path": rel, "reason": "not listed by a scanned .import sidecar",
                    "sizeBytes": path.stat().st_size}
            quarantine_candidates.append(item)
            findings.append(finding("UnclaimedImportCache", rel, "warning",
                                    "cache file is not named by a scanned import sidecar; review before quarantine"))

    uid_cache = root / ".godot" / "uid_cache.bin"
    cache_record = {"present": uid_cache.is_file(), "parsed": False, "sha256": None, "sizeBytes": None}
    if uid_cache.is_file() and not uid_cache.is_symlink():
        size = uid_cache.stat().st_size
        cache_record["sizeBytes"] = size
        if size <= UID_CACHE_MAX_BYTES:
            cache_record["sha256"] = _text_hash(uid_cache)
            findings.append(finding("OpaqueUidCache", ".godot/uid_cache.bin", "info",
                                    "Godot's binary UID cache is fingerprinted but not parsed; sidecar/reference checks remain static"))
        else:
            findings.append(finding("UidCacheTooLarge", ".godot/uid_cache.bin", "info",
                                    "UID cache exceeded the 64 MiB fingerprint limit"))
    elif uid_cache.is_symlink():
        findings.append(finding("LinkedUidCache", ".godot/uid_cache.bin", "error",
                                "UID cache symlink is not inspected"))

    return {"findings": findings, "sidecars": sidecars, "uidCount": len(uid_to_resources),
            "uidReferences": references, "importCacheFiles": len(cache_files),
            "claimedImportCacheFiles": len(claimed_cache), "uidCache": cache_record,
            "quarantineReport": {"automaticDeletion": False, "candidates": quarantine_candidates}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--max-files", type=int, default=20_000)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.max_files <= 50_000:
            raise ValueError("--max-files must be from 1 to 50000")
        root = project_root(args.project)
        report = audit(root, args.max_files)
        return finish("GodotUidCacheAuditor", report["findings"], args.text,
                      project=str(root), **{k: v for k, v in report.items() if k != "findings"},
                      limitations=["The binary .godot/uid_cache.bin is fingerprinted, not decoded; no cache repair, import, deletion, or quarantine move is performed.",
                                   "Dynamic UID creation and engine-version-specific cache semantics are not inferred."])
    except (OSError, ValueError) as exc:
        return finish("GodotUidCacheAuditor", [finding("SetupError", str(args.project), "error", str(exc))], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
