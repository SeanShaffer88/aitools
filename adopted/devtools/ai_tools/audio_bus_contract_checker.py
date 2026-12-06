"""Validate Godot audio bus wiring and measure local audio against a LUFS/headroom manifest."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess

from .common import finish, finding, read_text
from .godot_project import (decode_value, parse_sections, parse_settings, project_root,
                            relpath, resolve_res, section_properties, walk_project)

AUDIO_SUFFIXES = {".wav", ".ogg", ".mp3", ".flac", ".m4a", ".aac", ".opus", ".wma"}
PLAYER_TYPES = {"AudioStreamPlayer", "AudioStreamPlayer2D", "AudioStreamPlayer3D"}
MAX_MANIFEST_BYTES = 1024 * 1024
BUS_KEY = re.compile(r"^bus/(\d+)/(name|send)$")
SCRIPT_BUS_RE = re.compile(r"\b(?:\.bus\s*=\s*|AudioServer\.get_bus_index\s*\(\s*|AudioServer\.set_bus_send\s*\(\s*)\"([^\"]+)\"")
SEND_RE = re.compile(r"AudioServer\.set_bus_send\s*\(\s*\"([^\"]+)\"\s*,\s*\"([^\"]+)\"")


def _finite_number(value, label: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def _load_manifest(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MANIFEST_BYTES:
        raise ValueError("manifest must be a regular JSON file no larger than 1 MiB")
    document = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(document, dict) or document.get("schemaVersion") != 1:
        raise ValueError("manifest must be a JSON object with schemaVersion 1")
    if set(document) - {"schemaVersion", "assignments", "loudness"}:
        raise ValueError("manifest contains unsupported top-level fields")
    assignments = document.get("assignments", {})
    loudness = document.get("loudness", {})
    if not isinstance(assignments, dict) or not isinstance(loudness, dict):
        raise ValueError("assignments and loudness must be JSON objects")
    checked_assignments = {}
    for target, bus in assignments.items():
        if not isinstance(target, str) or "::" not in target or not target.startswith("res://"):
            raise ValueError(f"invalid assignment key {target!r}; use res://scene.tscn::NodePath")
        resource, node_path = target.split("::", 1)
        if not resource[6:] or not node_path or any(part in {"", ".", ".."} for part in resource[6:].split("/")):
            raise ValueError(f"unsafe assignment key {target!r}")
        if not isinstance(bus, str) or not bus or len(bus) > 128:
            raise ValueError(f"assignment for {target!r} must name a bus")
        checked_assignments[target] = bus
    checked_loudness = {}
    for resource, contract in loudness.items():
        if not isinstance(resource, str) or not resource.startswith("res://") or "::" in resource:
            raise ValueError(f"invalid loudness resource path {resource!r}")
        if any(part in {"", ".", ".."} for part in resource[6:].replace("\\", "/").split("/")):
            raise ValueError(f"unsafe loudness resource path {resource!r}")
        if Path(resource[6:]).suffix.lower() not in AUDIO_SUFFIXES:
            raise ValueError(f"loudness contract is not an audio resource path: {resource}")
        if not isinstance(contract, dict) or set(contract) - {"targetLufs", "toleranceLufs", "maxTruePeakDbtp"}:
            raise ValueError(f"loudness contract for {resource!r} has unsupported fields")
        if "targetLufs" not in contract or "maxTruePeakDbtp" not in contract:
            raise ValueError(f"loudness contract for {resource!r} requires targetLufs and maxTruePeakDbtp")
        target = _finite_number(contract["targetLufs"], f"{resource}.targetLufs")
        tolerance = _finite_number(contract.get("toleranceLufs", 1.0), f"{resource}.toleranceLufs")
        peak = _finite_number(contract["maxTruePeakDbtp"], f"{resource}.maxTruePeakDbtp")
        if not -70.0 <= target <= 0.0 or not 0.0 <= tolerance <= 20.0 or not -40.0 <= peak <= 0.0:
            raise ValueError(f"loudness contract for {resource!r} is outside supported LUFS/dBTP bounds")
        checked_loudness[resource] = {"targetLufs": target, "toleranceLufs": tolerance,
                                      "maxTruePeakDbtp": peak}
    return {"assignments": checked_assignments, "loudness": checked_loudness}


def _read_bus_layout(root: Path, settings: dict) -> tuple[dict[str, dict], list[dict], str | None]:
    audio_settings = settings.get("audio", {})
    layout_value = audio_settings.get("default_bus_layout")
    if not isinstance(layout_value, str) or not layout_value:
        return {"Master": {"index": 0, "send": "Master"}}, [], None
    layout_path = resolve_res(root, layout_value, must_exist=True)
    sections = parse_sections(read_text(layout_path))
    resource = next((section for section in sections if section["kind"] == "resource"), None)
    if resource is None:
        raise ValueError(f"audio bus layout has no [resource] section: {layout_value}")
    props = section_properties(resource)
    indexed: dict[int, dict] = {}
    for key, value in props.items():
        match = BUS_KEY.fullmatch(key)
        if not match:
            continue
        index = int(match.group(1))
        field = match.group(2)
        indexed.setdefault(index, {})[field] = value
    findings = []
    buses: dict[str, dict] = {}
    if not indexed:
        raise ValueError(f"audio bus layout contains no bus/0/name properties: {layout_value}")
    expected_indices = list(range(max(indexed) + 1))
    if sorted(indexed) != expected_indices:
        findings.append(finding("AudioBusIndexGap", relpath(root, layout_path), "error",
                                "bus indices are not contiguous from zero", indices=sorted(indexed)))
    for index, values in sorted(indexed.items()):
        name = values.get("name")
        if not isinstance(name, str) or not name:
            findings.append(finding("InvalidAudioBusName", relpath(root, layout_path), "error",
                                    f"bus/{index} has no valid name"))
            continue
        if name in buses:
            findings.append(finding("DuplicateAudioBusName", relpath(root, layout_path), "error",
                                    f"audio bus name {name!r} occurs more than once", bus=name))
            continue
        buses[name] = {"index": index, "send": values.get("send", "Master")}
    if not buses or buses.get("Master", {}).get("index") != 0:
        findings.append(finding("MissingMasterAudioBus", relpath(root, layout_path), "error",
                                "bus/0/name must be Master"))
    for name, values in buses.items():
        send = values.get("send")
        if not isinstance(send, str) or send not in buses:
            findings.append(finding("UnknownAudioBusSend", relpath(root, layout_path), "error",
                                    f"bus {name!r} sends to missing bus {send!r}", bus=name, send=send))
    return buses, findings, relpath(root, layout_path)


def _scene_node_paths(sections: list[dict]) -> dict[int, str]:
    paths: dict[int, str] = {}
    root_seen = False
    for index, section in enumerate(sections):
        if section["kind"] != "node":
            continue
        attrs = section["attrs"]
        name = str(decode_value(attrs.get("name", '""')))
        parent = str(decode_value(attrs.get("parent", '"."')))
        if not root_seen and parent in {"", "."}:
            paths[index] = "."
            root_seen = True
        elif parent in {"", "."}:
            paths[index] = name
        else:
            prefix = parent.strip("./")
            paths[index] = f"{prefix}/{name}" if prefix else name
    return paths


def _scan_players(root: Path, max_files: int) -> tuple[list[dict], list[dict]]:
    files = walk_project(root, {".tscn"}, max_files=max_files)
    players, findings = [], []
    for scene in files:
        text = read_text(scene)
        sections = parse_sections(text)
        ext_resources = {}
        for section in sections:
            if section["kind"] == "ext_resource":
                identity = str(decode_value(section["attrs"].get("id", '""')))
                resource = decode_value(section["attrs"].get("path", '""'))
                if isinstance(resource, str):
                    ext_resources[identity] = resource
        node_paths = _scene_node_paths(sections)
        scene_rel = relpath(root, scene)
        for index, section in enumerate(sections):
            if section["kind"] != "node":
                continue
            node_type = str(decode_value(section["attrs"].get("type", '""')))
            if node_type not in PLAYER_TYPES:
                continue
            props = section_properties(section)
            bus = props.get("bus", "Master")
            if not isinstance(bus, str):
                findings.append(finding("DynamicAudioBusAssignment", scene_rel, "warning",
                                        "serialized player bus is not a literal string", nodePath=node_paths.get(index, ".")))
                bus = None
            stream_raw = str(props.get("stream", ""))
            resource_id = re.search(r'(?:ExtResource|SubResource)\(\s*"([^"]+)"\s*\)', stream_raw)
            stream_path = ext_resources.get(resource_id.group(1), "") if resource_id else ""
            key = f"res://{scene_rel}::{node_paths.get(index, '.') }"
            players.append({"key": key, "scene": scene_rel, "nodePath": node_paths.get(index, "."),
                            "nodeType": node_type, "bus": bus, "stream": stream_path or None})
    return players, findings


def _scan_script_bus_references(root: Path, max_files: int) -> tuple[list[dict], list[dict]]:
    refs, findings = [], []
    for path in walk_project(root, {".gd", ".cs"}, max_files=max_files):
        text = read_text(path)
        for line_number, line in enumerate(text.splitlines(), 1):
            stripped = line.split("#", 1)[0].split("//", 1)[0]
            for match in SCRIPT_BUS_RE.finditer(stripped):
                bus = match.group(1)
                refs.append({"path": relpath(root, path), "line": line_number, "bus": bus,
                             "kind": "literal-script-bus-reference"})
            for match in SEND_RE.finditer(stripped):
                for bus in match.groups():
                    refs.append({"path": relpath(root, path), "line": line_number, "bus": bus,
                                 "kind": "literal-script-send"})
    return refs, findings


def _parse_loudnorm_json(stderr: str) -> dict:
    decoder = json.JSONDecoder()
    reports = []
    for position, char in enumerate(stderr):
        if char != "{":
            continue
        try:
            value, _end = decoder.raw_decode(stderr[position:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and "input_i" in value and "input_tp" in value:
            reports.append(value)
    if not reports:
        raise ValueError("ffmpeg did not emit loudnorm input_i/input_tp measurement JSON")
    return reports[-1]


def _measure(ffmpeg: Path, source: Path, timeout: int) -> dict:
    command = [str(ffmpeg), "-nostdin", "-hide_banner", "-nostats", "-loglevel", "info",
               "-protocol_whitelist", "file", "-i", str(source), "-map", "0:a:0",
               "-af", "loudnorm=I=-24:TP=-2:LRA=11:print_format=json", "-f", "null", "-"]
    env = {"PATH": os.defpath}
    if os.name == "nt":
        for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
            if key in os.environ:
                env[key] = os.environ[key]
    try:
        completed = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                   timeout=timeout, shell=False, env=env, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"ffmpeg timed out after {timeout} seconds") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-2000:]
        raise ValueError(f"ffmpeg exited {completed.returncode}: {detail}")
    raw = _parse_loudnorm_json(completed.stderr or "")
    measured = {}
    for key, label in (("input_i", "integratedLufs"), ("input_tp", "truePeakDbtp"),
                       ("input_lra", "loudnessRangeLu"), ("input_thresh", "gatingThresholdLufs")):
        value = raw.get(key)
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"ffmpeg emitted a non-numeric {key} measurement: {value!r}") from exc
        if not math.isfinite(number):
            raise ValueError(f"ffmpeg emitted a non-finite {key} measurement")
        measured[label] = number
    return measured


def audit(root: Path, manifest_path: Path, ffmpeg: Path | None, timeout: int, max_files: int) -> dict:
    manifest = _load_manifest(manifest_path)
    settings = parse_settings(read_text(root / "project.godot"))
    buses, findings, layout_path = _read_bus_layout(root, settings)
    players, player_findings = _scan_players(root, max_files)
    findings.extend(player_findings)
    seen_assignments = set()
    player_keys = {player["key"] for player in players}
    for player in players:
        key, bus = player["key"], player["bus"]
        if bus is not None and bus not in buses:
            findings.append(finding("UnknownAudioBusAssignment", player["scene"], "error",
                                    f"audio node {player['nodePath']!r} routes to undeclared bus {bus!r}",
                                    nodePath=player["nodePath"], bus=bus))
        if key not in manifest["assignments"]:
            findings.append(finding("MissingAudioBusContract", player["scene"], "error",
                                    f"audio player {player['nodePath']!r} has no manifest assignment", nodePath=player["nodePath"]))
            continue
        seen_assignments.add(key)
        expected = manifest["assignments"][key]
        if expected not in buses:
            findings.append(finding("UnknownContractAudioBus", key, "error",
                                    f"manifest names undeclared bus {expected!r}", bus=expected))
        if bus is not None and expected != bus:
            findings.append(finding("AudioBusContractMismatch", key, "error",
                                    f"serialized bus is {bus!r}; manifest requires {expected!r}",
                                    actual=bus, expected=expected))
    for key in sorted(set(manifest["assignments"]) - player_keys):
        findings.append(finding("StaleAudioBusContract", key, "warning",
                                "manifest assignment does not match a scanned local AudioStreamPlayer node"))
    script_refs, _ = _scan_script_bus_references(root, max_files)
    for reference in script_refs:
        if reference["bus"] not in buses:
            findings.append(finding("UnknownScriptAudioBus", reference["path"], "error",
                                    f"script references undeclared bus {reference['bus']!r}",
                                    line=reference["line"], bus=reference["bus"]))

    measured_rows = []
    if manifest["loudness"] and ffmpeg is None:
        findings.append(finding("FfmpegRequired", "", "error",
                                "loudness contracts require an explicit local --ffmpeg executable path"))
    for resource, contract in manifest["loudness"].items():
        try:
            source = resolve_res(root, resource, must_exist=True)
            raw_relative = root / resource[6:]
            if any(parent.is_symlink() for parent in (raw_relative, *raw_relative.parents) if parent != root.parent):
                raise ValueError("audio input path contains a symlink")
            if source.suffix.lower() not in AUDIO_SUFFIXES or source.is_symlink() or not source.is_file():
                raise ValueError("loudness input must be a regular local audio file")
            if ffmpeg is None:
                continue
            measured = _measure(ffmpeg, source, timeout)
            row = {"resource": resource, **measured, "contract": contract}
            measured_rows.append(row)
            if abs(measured["integratedLufs"] - contract["targetLufs"]) > contract["toleranceLufs"]:
                findings.append(finding("IntegratedLoudnessOutOfContract", resource, "error",
                                        f"measured integrated loudness {measured['integratedLufs']:.2f} LUFS is outside target tolerance",
                                        actualLufs=measured["integratedLufs"], targetLufs=contract["targetLufs"],
                                        toleranceLufs=contract["toleranceLufs"]))
            if measured["truePeakDbtp"] > contract["maxTruePeakDbtp"]:
                findings.append(finding("TruePeakHeadroomExceeded", resource, "error",
                                        f"measured true peak {measured['truePeakDbtp']:.2f} dBTP exceeds headroom ceiling",
                                        actualDbtp=measured["truePeakDbtp"],
                                        maxTruePeakDbtp=contract["maxTruePeakDbtp"]))
        except (OSError, ValueError) as exc:
            findings.append(finding("LoudnessMeasurementFailed", resource, "error", str(exc)))
    return {"findings": findings, "buses": buses, "busLayout": layout_path,
            "players": players, "scriptBusReferences": script_refs, "loudnessMeasurements": measured_rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--manifest", required=True, type=Path,
                        help="JSON schemaVersion 1 bus assignments and optional loudness contracts")
    parser.add_argument("--ffmpeg", type=Path,
                        help="explicit local ffmpeg executable; required when manifest has loudness contracts")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--max-files", type=int, default=20_000)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.timeout <= 3600 or not 1 <= args.max_files <= 50_000:
            raise ValueError("timeout must be 1..3600 and max-files 1..50000")
        root = project_root(args.project)
        ffmpeg = None
        if args.ffmpeg:
            if args.ffmpeg.is_symlink() or not args.ffmpeg.is_file():
                raise ValueError("--ffmpeg must be an explicit regular local executable file")
            ffmpeg = args.ffmpeg.resolve(strict=True)
        report = audit(root, args.manifest, ffmpeg, args.timeout, args.max_files)
        return finish("AudioBusContractChecker", report["findings"], args.text, project=str(root),
                      busLayout=report["busLayout"], buses=report["buses"], players=report["players"],
                      scriptBusReferences=report["scriptBusReferences"],
                      loudnessMeasurements=report["loudnessMeasurements"], telemetry=False,
                      networkAccess="NotPerformed", buildsRun=False,
                      limitations=["Checks serialized AudioStreamPlayer nodes and literal script bus references; runtime-created players/bus graphs and instanced scene descendants may be invisible.",
                                   "Loudness requires the explicitly selected local ffmpeg and uses its EBU R128 loudnorm measurement; no normalization or source modification is performed.",
                                   "No network protocols are enabled for ffmpeg input, and no telemetry/network service is used by this tool."])
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return finish("AudioBusContractChecker", [finding("SetupError", str(args.project), "error", str(exc))],
                      args.text, telemetry=False, networkAccess="NotPerformed")


if __name__ == "__main__":
    raise SystemExit(main())
