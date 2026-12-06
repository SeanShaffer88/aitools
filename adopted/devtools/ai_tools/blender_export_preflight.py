"""Headless Blender export checks for transforms, topology, materials, clips, and units."""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import time

from .art_common import emit_result, new_output_directory, write_json
from .blender_bridge import resolve_blender, run_blender_script
from .common import walk_files


def collect_blends(path: Path, max_files: int) -> tuple[Path, list[Path]]:
    raw = Path(path)
    if raw.is_symlink():
        raise ValueError("input path must not be a symlink")
    resolved = raw.resolve(strict=True)
    if resolved.is_file():
        if resolved.suffix.lower() != ".blend":
            raise ValueError("single-file input must be .blend")
        return resolved.parent, [resolved]
    if not resolved.is_dir():
        raise ValueError("input must be a .blend file or directory")
    files = walk_files(resolved, {".blend"}, max_files)
    return resolved, files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="one .blend file or a directory of .blend files")
    parser.add_argument("--blender", help="explicit local Blender executable path")
    parser.add_argument("--target", choices=("godot", "unity"), default="godot")
    parser.add_argument("--expected-unit-scale", type=float, default=1.0,
                        help="expected Blender scene unit scale; default 1.0")
    parser.add_argument("--cleanup", action="store_true", help="apply rotation/scale and save a new .blend copy (never edits source)")
    parser.add_argument("--export-format", choices=("auto", "glb", "fbx"), default="auto")
    parser.add_argument("--output-dir", type=Path, help="new output directory for cleaned copies and/or exports")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--max-files", type=int, default=1000)
    parser.add_argument("--watch", action="store_true", help="poll a directory for changed .blend files")
    parser.add_argument("--watch-seconds", type=int, default=60, help="watch duration (1..86400; default 60)")
    parser.add_argument("--interval", type=float, default=2.0, help="poll interval seconds (0.5..30)")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not args.blender:
            raise ValueError("supply --blender explicitly; no Blender installation is downloaded or selected automatically")
        blender = resolve_blender(args.blender)
        if not math.isfinite(args.expected_unit_scale) or not 0 < args.expected_unit_scale <= 1_000_000:
            raise ValueError("--expected-unit-scale must be finite and greater than 0")
        if not 1 <= args.timeout <= 1800 or not 1 <= args.max_files <= 20_000:
            raise ValueError("timeout or max-files is outside supported bounds")
        if args.watch and (args.cleanup or args.export_format != "auto"):
            raise ValueError("watch mode is read-only; do not combine it with cleanup or export")
        if not 1 <= args.watch_seconds <= 86400 or not 0.5 <= args.interval <= 30:
            raise ValueError("watch duration or interval is outside supported bounds")
        if (args.cleanup or args.export_format != "auto") and not args.output_dir:
            raise ValueError("--output-dir is required for cleanup/export")
        root, files = collect_blends(args.input, args.max_files)
        if not files:
            raise ValueError("no .blend files found")
        format_name = args.export_format
        if format_name == "auto":
            format_name = "glb" if args.target == "godot" else "fbx"
        if (args.target == "godot" and format_name != "glb") or (args.target == "unity" and format_name != "fbx"):
            raise ValueError("Godot profile exports GLB and Unity profile exports FBX; choose a matching target/format")
        expected_forward = "-Z" if args.target == "godot" else "Z"
        expected_up = "Y"
        findings, checked = [], []
        def process(path: Path, stage=None):
            rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.name
            try:
                config = {"mode": "preflight", "target": args.target,
                          "expectedUnitScale": args.expected_unit_scale,
                          "expectedForwardAxis": expected_forward, "expectedUpAxis": expected_up,
                          "cleanup": args.cleanup}
                if stage is not None:
                    base = stage / "artifacts" / Path(rel)
                    if args.cleanup:
                        cleaned = base.with_suffix(".cleaned.blend")
                        config["cleanedPath"] = str(cleaned)
                    if args.export_format != "auto":
                        suffix = ".glb" if format_name == "glb" else ".fbx"
                        export = base.with_suffix(suffix)
                        config["exportPath"] = str(export)
                report = run_blender_script(blender, path, "preflight.py", config, args.timeout)
                if report.get("error"):
                    findings.append({"code": "BlenderInspectionError", "path": rel, "severity": "error",
                                     "message": report["error"], "traceback": report.get("traceback")})
                for finding in report.get("findings", []):
                    findings.append({**finding, "path": rel + (" :: " + str(finding.get("object") or finding.get("action"))
                                      if finding.get("object") or finding.get("action") else "")})
                checked.append({"path": rel, "report": report})
            except Exception as exc:
                findings.append({"code": "BlenderInspectionError", "path": rel, "severity": "error", "message": str(exc)})
        if args.watch:
            if not root.is_dir():
                raise ValueError("--watch requires a directory input")
            seen = {}
            events = 0
            for path in files:
                stat = path.stat()
                seen[str(path)] = (stat.st_mtime_ns, stat.st_size)
                process(path)
                events += 1
            deadline = time.monotonic() + args.watch_seconds
            while time.monotonic() < deadline:
                time.sleep(min(args.interval, max(0.0, deadline - time.monotonic())))
                current = walk_files(root, {".blend"}, args.max_files)
                for path in current:
                    stat = path.stat()
                    signature = (stat.st_mtime_ns, stat.st_size)
                    if seen.get(str(path)) != signature:
                        seen[str(path)] = signature
                        process(path)
                        events += 1
            extra = {"watchEvents": events, "watchSeconds": args.watch_seconds}
        elif args.output_dir:
            with new_output_directory(args.output_dir, [root]) as stage:
                for path in files:
                    process(path, stage)
                final_root = Path(args.output_dir).parent.resolve() / Path(args.output_dir).name
                stage_prefix = str(stage)
                final_prefix = str(final_root)
                for item in checked:
                    item["report"] = _rewrite_paths(item["report"], stage_prefix, final_prefix)
                write_json(stage / "preflight-report.json", {"schemaVersion": 1, "tool": "BlenderExportPreflight",
                    "checked": checked, "findings": findings})
            extra = {"outputDirectory": str(args.output_dir), "exportFormat": format_name if args.export_format != "auto" or args.cleanup else None}
        else:
            for path in files:
                process(path)
            extra = {}
        return emit_result("BlenderExportPreflight", findings, args.text, blendCount=len(checked),
                           target=args.target, engineVersionNote="Target profile is declared by the caller; Blender API availability varies by installation.",
                           checked=checked, **extra)
    except (OSError, ValueError, TypeError) as exc:
        return emit_result("BlenderExportPreflight", [{"code": "SetupError", "path": str(args.input),
            "severity": "error", "message": str(exc)}], args.text)


def _rewrite_paths(value, old_prefix: str, new_prefix: str):
    if isinstance(value, str):
        if value == old_prefix or value.startswith(old_prefix + os.sep):
            return new_prefix + value[len(old_prefix):]
        return value
    if isinstance(value, list):
        return [_rewrite_paths(item, old_prefix, new_prefix) for item in value]
    if isinstance(value, dict):
        return {key: _rewrite_paths(item, old_prefix, new_prefix) for key, item in value.items()}
    return value


if __name__ == "__main__":
    raise SystemExit(main())
