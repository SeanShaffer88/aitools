"""Find static project orphans/broken links for Godot, Unity, and Blender projects."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil

from .art_common import emit_result, sha256_file, write_json
from .blender_bridge import resolve_blender, run_blender_script
from .common import read_text, walk_files

GODOT_TEXT = {".tscn", ".tres", ".gd", ".cs", ".godot", ".cfg", ".import", ".json", ".txt", ".gdshader", ".shader"}
UNITY_TEXT = {".unity", ".prefab", ".asset", ".mat", ".controller", ".anim", ".overridecontroller",
              ".cs", ".shader", ".compute", ".json", ".meta", ".asmdef", ".uxml", ".uss"}
GODOT_CANDIDATES = {".png": "texture", ".jpg": "texture", ".jpeg": "texture", ".webp": "texture",
                    ".svg": "texture", ".wav": "audio", ".ogg": "audio", ".mp3": "audio", ".flac": "audio",
                    ".gd": "script", ".cs": "script"}
UNITY_CANDIDATES = {".png": "texture", ".jpg": "texture", ".jpeg": "texture", ".tga": "texture", ".psd": "texture",
                    ".wav": "audio", ".ogg": "audio", ".mp3": "audio", ".aiff": "audio", ".flac": "audio",
                    ".cs": "script", ".shader": "shader", ".compute": "shader"}
BLENDER_CANDIDATES = {".png": "texture", ".jpg": "texture", ".jpeg": "texture", ".tif": "texture", ".tiff": "texture",
                      ".exr": "texture", ".hdr": "texture", ".wav": "audio", ".ogg": "audio", ".mp3": "audio",
                      ".flac": "audio", ".blend": "blend-library", ".py": "script"}
RES_PATH = re.compile(r"res://([^\"'\s\]\)\},]+)")
GODOT_UID = re.compile(r"uid://[A-Za-z0-9_/-]+")
DYNAMIC_PATH = re.compile(r"(?:%[-+ 0#]*\d*(?:\.\d+)?[sdifxXo]|\{[A-Za-z0-9_]*\})")
UNITY_GUID = re.compile(r"\bguid\s*:\s*([0-9a-fA-F]{32})\b")


def normalize_ref(value: str) -> str:
    value = value.split("::", 1)[0].replace("\\", "/")
    if not value or value.startswith("/") or re.match(r"^[A-Za-z]:", value):
        raise ValueError("resource path must be relative to the project")
    parts = PurePosixPath(value).parts
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("resource path contains an unsafe segment")
    return "/".join(parts)


def classify(path: Path, mapping: dict[str, str]) -> str | None:
    return mapping.get(path.suffix.lower())


def read_static(path: Path, findings: list, rel: str):
    try:
        return read_text(path)
    except (OSError, ValueError) as exc:
        findings.append({"code": "TextScanUnknown", "path": rel, "severity": "info", "message": str(exc)})
        return ""


def sweep_godot(root: Path, files: list[Path]):
    findings, referenced, dynamic, uid_references = [], set(), 0, 0
    file_names = {p.relative_to(root).as_posix(): p for p in files}
    case_names = {}
    for rel in file_names:
        case_names.setdefault(rel.casefold(), rel)
    for source in files:
        if source.suffix.lower() not in GODOT_TEXT:
            continue
        rel = source.relative_to(root).as_posix()
        text = read_static(source, findings, rel)
        uid_references += len(GODOT_UID.findall(text))
        for match in RES_PATH.finditer(text):
            literal = match.group(1)
            if DYNAMIC_PATH.search(literal):
                dynamic += 1
                continue
            try:
                target_rel = normalize_ref(literal)
            except ValueError as exc:
                findings.append({"code": "UnsafeResourcePath", "path": rel, "severity": "error",
                                 "message": f"res://{literal}: {exc}"})
                continue
            target = root.joinpath(*target_rel.split("/"))
            if target_rel in file_names:
                referenced.add(target_rel)
            elif target.exists() and target.is_dir():
                continue
            elif target_rel.casefold() in case_names:
                actual = case_names[target_rel.casefold()]
                referenced.add(actual)
                findings.append({"code": "ResourceCaseMismatch", "path": rel, "severity": "warning",
                                 "message": f"reference res://{target_rel} differs in case from {actual}"})
            else:
                findings.append({"code": "BrokenResourceLink", "path": rel, "severity": "error",
                                 "message": f"missing res://{target_rel}"})
    if dynamic:
        findings.append({"code": "DynamicResourcePaths", "path": "", "severity": "info",
                         "message": "some formatted res:// paths cannot be resolved statically",
                         "occurrences": dynamic})
    if uid_references:
        findings.append({"code": "GodotUidReferences", "path": "", "severity": "info",
                         "message": "uid:// references are counted but not resolved without Godot's UID cache/editor import data",
                         "occurrences": uid_references})
    candidates = []
    for path in files:
        kind = classify(path, GODOT_CANDIDATES)
        if not kind:
            continue
        rel = path.relative_to(root).as_posix()
        if rel not in referenced:
            candidates.append({"path": rel, "kind": kind, "confidence": "heuristic"})
    return findings, candidates, {"referencedFiles": len(referenced), "dynamicPaths": dynamic,
                                  "unresolvedUidReferences": uid_references}


def sweep_unity(root: Path, files: list[Path]):
    findings, guid_to_path, referenced, unknown, dynamic = [], {}, set(), set(), 0
    meta_references = []
    file_names = {p.relative_to(root).as_posix(): p for p in files}
    for meta in files:
        if meta.suffix.lower() != ".meta":
            continue
        rel = meta.relative_to(root).as_posix()
        text = read_static(meta, findings, rel)
        matches = UNITY_GUID.findall(text)
        if not matches:
            continue
        guid = matches[0].lower()
        asset_rel = rel[:-5] if rel.lower().endswith(".meta") else rel
        if guid in guid_to_path and guid_to_path[guid] != asset_rel:
            findings.append({"code": "DuplicateUnityGuid", "path": rel, "severity": "error",
                             "message": f"GUID {guid} is also assigned to {guid_to_path[guid]}"})
        else:
            guid_to_path[guid] = asset_rel
        meta_references.extend(match.lower() for match in matches[1:])
    for guid in meta_references:
        if guid.startswith("0000000000000000"):
            continue
        target = guid_to_path.get(guid)
        if target is None:
            unknown.add(guid)
        else:
            referenced.add(target)
    for source in files:
        if source.suffix.lower() not in UNITY_TEXT or source.suffix.lower() == ".meta":
            continue
        rel = source.relative_to(root).as_posix()
        text = read_static(source, findings, rel)
        for match in UNITY_GUID.finditer(text):
            guid = match.group(1).lower()
            if guid.startswith("0000000000000000"):
                continue  # Unity built-in resources do not have project .meta files.
            target = guid_to_path.get(guid)
            if target is None:
                unknown.add(guid)
            else:
                referenced.add(target)
        if "Resources.Load" in text or "AssetBundle.Load" in text or "StreamingAssets" in text:
            dynamic += 1
    for guid in sorted(unknown):
        findings.append({"code": "BrokenUnityGuid", "path": "", "severity": "error",
                         "message": f"GUID {guid} has no matching project .meta file"})
    if dynamic:
        findings.append({"code": "DynamicUnityLoads", "path": "", "severity": "info",
                         "message": "string-based Resources/AssetBundle/StreamingAssets loads are not resolved statically",
                         "occurrences": dynamic})
    candidates = []
    for path in files:
        kind = classify(path, UNITY_CANDIDATES)
        if not kind:
            continue
        rel = path.relative_to(root).as_posix()
        folded = rel.casefold()
        if "/resources/" in ("/" + folded + "/") or "/streamingassets/" in ("/" + folded + "/"):
            continue
        if rel not in referenced:
            candidates.append({"path": rel, "kind": kind, "confidence": "heuristic"})
    return findings, candidates, {"guidCount": len(guid_to_path), "referencedFiles": len(referenced),
                                  "brokenGuidCount": len(unknown), "dynamicLoadMarkers": dynamic}


def _path_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def sweep_blender(root: Path, files: list[Path], blender: str, timeout: int, entry_point: str | None):
    findings, candidates, referenced, external = [], [], set(), []
    blend_files = [p for p in files if p.suffix.lower() == ".blend"]
    if not blend_files:
        raise ValueError("no .blend files found")
    for source in blend_files:
        rel_source = source.relative_to(root).as_posix()
        try:
            report = run_blender_script(blender, source, "preflight.py", {"mode": "references"}, timeout)
            for item in report.get("references", []):
                raw = item.get("path", "")
                try:
                    target = Path(raw).resolve(strict=False)
                except (OSError, RuntimeError):
                    target = Path(raw)
                if _path_within(target, root):
                    rel = target.relative_to(root).as_posix()
                    if target.exists():
                        referenced.add(rel)
                    else:
                        findings.append({"code": "BrokenBlenderLink", "path": rel_source, "severity": "error",
                                         "message": f"missing external {item.get('kind', 'file')} reference: {rel}"})
                elif raw:
                    external.append({"source": rel_source, "kind": item.get("kind"), "path": raw,
                                     "exists": bool(item.get("exists"))})
                    if not item.get("exists"):
                        findings.append({"code": "ExternalBlenderLinkMissing", "path": rel_source, "severity": "warning",
                                         "message": f"external reference does not exist: {raw}"})
        except Exception as exc:
            findings.append({"code": "BlenderReferenceScanError", "path": rel_source,
                             "severity": "error", "message": str(exc)})
    for path in files:
        kind = classify(path, BLENDER_CANDIDATES)
        if not kind:
            continue
        rel = path.relative_to(root).as_posix()
        if entry_point and rel == entry_point.replace("\\", "/"):
            continue
        if rel not in referenced:
            candidates.append({"path": rel, "kind": kind, "confidence": "heuristic"})
    return findings, candidates, {"blendFiles": len(blend_files), "referencedFiles": len(referenced),
                                  "externalReferences": external}


def validate_quarantine_target(target: Path, root: Path) -> Path:
    raw = Path(target)
    if not raw.name or raw.name in {".", ".."}:
        raise ValueError("quarantine must name a new directory")
    raw_parent = raw.parent.absolute()
    for item in (raw_parent, *raw_parent.parents):
        if item.is_symlink():
            raise ValueError("quarantine path ancestors must not be symlinks")
    parent = raw_parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("quarantine parent must already exist")
    destination = parent / raw.name
    if destination.exists() or destination.is_symlink():
        raise ValueError("quarantine directory must not already exist")
    if destination == root or _path_within(destination, root):
        raise ValueError("quarantine directory must be outside the scanned project")
    return destination


def quarantine_files(root: Path, candidates: list[dict], selected: set[str], target: Path):
    destination = validate_quarantine_target(target, root)
    selected_items = [item for item in candidates if not selected or item["path"] in selected]
    if selected and selected - {item["path"] for item in candidates}:
        missing = sorted(selected - {item["path"] for item in candidates})
        raise ValueError("selected path is not a detected orphan: " + ", ".join(missing))
    if not selected_items:
        raise ValueError("no orphan files selected for quarantine")
    folds = [item["path"].casefold() for item in selected_items]
    if len(folds) != len(set(folds)):
        raise ValueError("case-colliding orphan paths cannot be quarantined safely")
    total_bytes = 0
    for item in selected_items:
        source = root.joinpath(*item["path"].split("/"))
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"source changed or is linked; refusing quarantine: {item['path']}")
        size = source.stat().st_size
        if size > 512 * 1024 * 1024:
            raise ValueError(f"file exceeds the 512 MiB quarantine limit: {item['path']}")
        total_bytes += size
        if total_bytes > 2 * 1024 * 1024 * 1024:
            raise ValueError("selected quarantine set exceeds the 2 GiB cumulative limit")
    # Create an exclusive new directory, copy and verify every file, then unlink sources only after all copies exist.
    destination.mkdir(mode=0o700)
    copied = []
    for item in selected_items:
        rel = item["path"]
        source = root.joinpath(*rel.split("/"))
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"source changed or is linked; refusing quarantine: {rel}")
        target_file = destination.joinpath(*rel.split("/"))
        target_file.parent.mkdir(parents=True, exist_ok=True)
        before_hash = sha256_file(source)
        before_size = source.stat().st_size
        with source.open("rb") as src, target_file.open("xb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        if target_file.stat().st_size != before_size or sha256_file(target_file) != before_hash:
            raise ValueError(f"copied quarantine hash/size mismatch; source retained: {rel}")
        copied.append({"path": rel, "kind": item["kind"], "sha256": before_hash, "bytes": before_size})
    for item in copied:
        source = root.joinpath(*item["path"].split("/"))
        if not source.is_file() or source.is_symlink() or source.stat().st_size != item["bytes"] or sha256_file(source) != item["sha256"]:
            raise ValueError(f"source changed after copy; both copies retained: {item['path']}")
    write_json(destination / "quarantine-manifest.json", {"schemaVersion": 1,
        "purpose": "Quarantined static-analysis candidates; no deletion performed",
        "files": copied})
    for item in copied:
        root.joinpath(*item["path"].split("/")).unlink()
    return destination, copied


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="Godot/Unity project directory or Blender .blend/project directory")
    parser.add_argument("--engine", choices=("auto", "godot", "unity", "blender"), default="auto")
    parser.add_argument("--blender", help="explicit local Blender executable for .blend reference analysis")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--max-files", type=int, default=20_000)
    parser.add_argument("--entry-point", help="relative Blender .blend entry file to exclude from orphan candidates")
    parser.add_argument("--quarantine", type=Path, help="new external directory where selected orphans will be copied")
    parser.add_argument("--select", action="append", default=[], help="relative orphan path to quarantine; repeatable")
    parser.add_argument("--all-detected", action="store_true", help="explicitly select every detected orphan for quarantine")
    parser.add_argument("--apply", action="store_true", help="copy, hash-verify, then move selected files (otherwise plan only)")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw = args.project
        if raw.is_symlink():
            raise ValueError("project path must not be a symlink")
        resolved = raw.resolve(strict=True)
        if resolved.is_file() and resolved.suffix.lower() == ".blend":
            root = resolved.parent
            auto_entry = resolved.relative_to(root).as_posix()
        elif resolved.is_dir():
            root = resolved
            auto_entry = None
        else:
            raise ValueError("project must be a directory or .blend file")
        if not 1 <= args.max_files <= 20_000 or not 1 <= args.timeout <= 1800:
            raise ValueError("max-files or timeout is outside supported bounds")
        if args.apply and not args.quarantine:
            raise ValueError("--apply requires --quarantine")
        if args.select and not args.quarantine:
            raise ValueError("--select requires --quarantine")
        if args.all_detected and not args.quarantine:
            raise ValueError("--all-detected requires --quarantine")
        if args.all_detected and args.select:
            raise ValueError("use either --all-detected or repeated --select, not both")
        if args.apply and not (args.select or args.all_detected):
            raise ValueError("--apply requires one or more --select paths or explicit --all-detected")
        files = walk_files(root, None, args.max_files)
        engine = args.engine
        if engine == "auto":
            if (root / "project.godot").is_file():
                engine = "godot"
            elif (root / "Assets").is_dir():
                engine = "unity"
            elif any(path.suffix.lower() == ".blend" for path in files):
                engine = "blender"
            else:
                raise ValueError("could not identify Godot, Unity, or Blender project; use --engine")
        if engine == "godot":
            findings, candidates, summary = sweep_godot(root, files)
        elif engine == "unity":
            findings, candidates, summary = sweep_unity(root, files)
        else:
            if not args.blender:
                raise ValueError("Blender reference scans require an explicit --blender executable")
            blender = resolve_blender(args.blender)
            entry = args.entry_point or auto_entry
            findings, candidates, summary = sweep_blender(root, files, blender, args.timeout, entry)
        selected = set()
        for value in args.select:
            normalized = value.replace("\\", "/")
            if normalized.startswith("/") or ".." in PurePosixPath(normalized).parts:
                raise ValueError("--select values must be safe project-relative paths")
            selected.add(normalized)
        candidate_paths = {item["path"] for item in candidates}
        if selected - candidate_paths:
            raise ValueError("selected path is not a detected orphan: " + ", ".join(sorted(selected - candidate_paths)))
        planned_quarantine = validate_quarantine_target(args.quarantine, root) if args.quarantine else None
        quarantine_plan = []
        for item in candidates:
            if planned_quarantine and (not selected or item["path"] in selected):
                quarantine_plan.append({**item, "destination": (planned_quarantine.name + "/" + item["path"])})
        moved = []
        quarantine_path = None
        if args.quarantine and args.apply:
            quarantine_path, moved = quarantine_files(root, candidates, selected, args.quarantine)
            for item in moved:
                findings.append({"code": "QuarantinedOrphan", "path": item["path"], "severity": "info",
                                 "message": "verified copy moved to quarantine; not deleted",
                                 "quarantine": str(quarantine_path / item["path"]), "sha256": item["sha256"]})
        for item in candidates:
            findings.append({"code": "PotentialOrphan", "path": item["path"], "severity": "warning",
                             "message": f"no static reference found for candidate {item['kind']}; dynamic loading may make this intentional",
                             "kind": item["kind"], "confidence": item["confidence"]})
        if args.quarantine and not args.apply:
            findings.append({"code": "QuarantinePlanOnly", "path": str(args.quarantine), "severity": "info",
                             "message": "no files moved; add --apply only after reviewing the static orphan list",
                             "plannedFiles": len(quarantine_plan)})
        return emit_result("ScenePrefabSweeper", findings, args.text, engine=engine,
                           projectRoot=str(root), fileCount=len(files), orphanCount=len(candidates),
                           candidates=candidates, summary=summary, quarantinePlan=quarantine_plan,
                           quarantineDirectory=str(quarantine_path) if quarantine_path else None,
                           movedFiles=moved)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return emit_result("ScenePrefabSweeper", [{"code": "SetupError", "path": str(args.project),
            "severity": "error", "message": str(exc)}], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
