"""Validate Godot export presets, required project references, and include/exclude filters."""
from __future__ import annotations

import argparse
import fnmatch
from pathlib import Path
import re

from .common import finish, finding, read_text
from .godot_project import (parse_settings, project_root, relpath, resolve_res,
                            res_path, walk_project)

ANDROID_ID = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
TEAM_ID = re.compile(r"[A-Z0-9]{10}")


def _filters(value) -> list[str]:
    if not isinstance(value, str):
        return []
    return [part.strip().replace("\\", "/") for part in re.split(r"[,;]", value) if part.strip()]


def _matches(pattern: str, files: list[str]) -> list[str]:
    normalized = pattern.removeprefix("res://").lstrip("/")
    return [path for path in files if fnmatch.fnmatchcase(path, normalized)]


def _reachable(root: Path, settings: dict, max_files: int) -> tuple[set[str], list[dict]]:
    critical: set[str] = set()
    issues: list[dict] = []
    queue = []
    main_scene = settings.get("application", {}).get("run/main_scene")
    if isinstance(main_scene, str) and main_scene:
        queue.append(main_scene)
    for value in settings.get("autoload", {}).values():
        if isinstance(value, str):
            queue.append(value.removeprefix("*"))
    files = walk_project(root, max_files=max_files)
    scanned = set()
    while queue and len(scanned) < 20_000:
        value = queue.pop()
        if not value.startswith("res://"):
            continue
        try:
            path = resolve_res(root, value, must_exist=True)
        except (OSError, ValueError) as exc:
            issues.append(finding("MissingCriticalResource", "project.godot", "error", str(exc), resource=value))
            continue
        rel = relpath(root, path)
        critical.add(rel)
        if path in scanned:
            continue
        scanned.add(path)
        if path.suffix.lower() in {".tscn", ".tres", ".gd", ".cs", ".gdshader", ".shader"}:
            try:
                text = read_text(path)
            except (OSError, ValueError):
                continue
            for reference in re.findall(r'res://[^"\'\s,\]\)]+', text):
                if reference not in critical:
                    queue.append(reference)
    return critical, issues


def audit(root: Path, max_files: int) -> dict:
    findings: list[dict] = []
    config = root / "export_presets.cfg"
    if not config.is_file() or config.is_symlink():
        return {"findings": [finding("MissingExportPresets", "export_presets.cfg", "error",
                                     "Godot export_presets.cfg is missing or linked")], "presets": []}
    project_settings = parse_settings(read_text(root / "project.godot"))
    preset_settings = parse_settings(read_text(config))
    files = [relpath(root, p) for p in walk_project(root, max_files=max_files)]
    critical, critical_findings = _reachable(root, project_settings, max_files)
    findings.extend(critical_findings)
    presets: dict[str, dict] = {}
    options: dict[str, dict] = {}
    for section, values in preset_settings.items():
        match = re.fullmatch(r"(preset\.\d+)(\.options)?", section)
        if not match:
            continue
        (options if match.group(2) else presets)[match.group(1)] = values
    if not presets:
        findings.append(finding("NoExportPresets", "export_presets.cfg", "error",
                                "no [preset.N] sections were found"))
    reports = []
    for section, values in sorted(presets.items(), key=lambda item: int(item[0].split(".")[1])):
        name = str(values.get("name", section))
        platform = str(values.get("platform", ""))
        row_findings = []
        if not platform:
            row_findings.append(finding("MissingPresetPlatform", "export_presets.cfg", "error",
                                         f"preset {name!r} has no platform"))
        preset_options = options.get(section, {})
        include = _filters(values.get("include_filter", ""))
        exclude = _filters(values.get("exclude_filter", ""))
        include_matches = {pattern: _matches(pattern, files) for pattern in include}
        for pattern, matches in include_matches.items():
            if not matches:
                row_findings.append(finding("UnmatchedIncludeFilter", "export_presets.cfg", "warning",
                                             f"preset {name!r} include filter {pattern!r} matches no project files"))
        excluded_critical = sorted(path for path in critical
                                   if any(fnmatch.fnmatchcase(path, pattern.removeprefix("res://").lstrip("/"))
                                          for pattern in exclude))
        if excluded_critical:
            row_findings.append(finding("CriticalResourceExcluded", "export_presets.cfg", "error",
                                         f"preset {name!r} excludes main-scene/autoload resources",
                                         resources=excluded_critical))
        platform_key = platform.casefold()
        if "android" in platform_key:
            app_id = next((preset_options[key] for key in ("package/unique_name", "package/name", "application/identifier")
                           if key in preset_options), None)
            if not isinstance(app_id, str) or not ANDROID_ID.fullmatch(app_id):
                row_findings.append(finding("InvalidAndroidPackageName", "export_presets.cfg", "error",
                                             f"preset {name!r} needs a valid dotted Android package identifier"))
        if "ios" in platform_key:
            team = next((preset_options[key] for key in ("application/team_id", "application/app_store_team_id",
                         "application/developer_team_id") if key in preset_options), None)
            if not isinstance(team, str) or not TEAM_ID.fullmatch(team):
                row_findings.append(finding("MissingIosTeamId", "export_presets.cfg", "error",
                                             f"preset {name!r} needs a 10-character Apple team identifier"))
            bundle = next((preset_options[key] for key in ("application/bundle_identifier", "application/identifier")
                           if key in preset_options), None)
            if not isinstance(bundle, str) or not ANDROID_ID.fullmatch(bundle):
                row_findings.append(finding("InvalidIosBundleId", "export_presets.cfg", "error",
                                             f"preset {name!r} needs a valid dotted bundle identifier"))
        findings.extend(row_findings)
        reports.append({"name": name, "section": section, "platform": platform,
                        "exportFilter": values.get("export_filter"), "includeFilters": include,
                        "excludeFilters": exclude, "criticalResources": sorted(critical),
                        "includeMatches": {pattern: len(matches) for pattern, matches in include_matches.items()},
                        "findingCount": len(row_findings)})
    return {"findings": findings, "presets": reports, "criticalResourceCount": len(critical)}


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
        return finish("ExportPresetIntegrityLinter", report["findings"], args.text,
                      project=str(root), presets=report["presets"],
                      criticalResourceCount=report.get("criticalResourceCount", 0),
                      buildsRun=False, signingPerformed=False,
                      limitations=["Filters use local filename glob matching; Godot platform export plugins and engine-specific default exclusions are not executed.",
                                   "Reachability is a static res:// scan from main scene and autoload scripts; dynamic paths and editor plugins may add dependencies."])
    except (OSError, ValueError) as exc:
        return finish("ExportPresetIntegrityLinter", [finding("SetupError", str(args.project), "error", str(exc))], args.text,
                      buildsRun=False, signingPerformed=False)


if __name__ == "__main__":
    raise SystemExit(main())
