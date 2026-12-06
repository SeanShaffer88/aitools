"""Compare serialized SpriteFrames animations with scene consumers and an optional frame/FPS contract."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re

from .common import finish, finding, read_text
from .godot_project import (array_field, decode_value, parse_array_of_dicts, parse_ext_resources,
                            parse_sections, project_root, relpath, resolve_res, section_properties,
                            walk_project)
from .autoload_signal_graph_validator import normalize_node_path

MAX_CONTRACT_BYTES = 1024 * 1024


def _resource_id(raw: str) -> str | None:
    match = re.search(r'(?:SubResource|ExtResource)\(\s*"([^"]+)"\s*\)', raw)
    return match.group(1) if match else None


def _animation_rows(text: str) -> list[tuple[str, dict]]:
    rows = []
    for item in parse_array_of_dicts(text, "animations"):
        name_match = re.search(r'"name"\s*:\s*&?"((?:\\.|[^"\\])*)"', item)
        if not name_match:
            continue
        name_raw = '"' + name_match.group(1) + '"'
        name = decode_value(name_raw)
        fps_match = re.search(r'"speed"\s*:\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)', item)
        frames_text = array_field(item, "frames") or ""
        frame_count = len(re.findall(r'"texture"\s*:', frames_text))
        if not frame_count:
            frame_count = len(re.findall(r'(?:SubResource|ExtResource)\(', frames_text))
        rows.append((str(name), {"frames": frame_count,
                                 "fps": float(fps_match.group(1)) if fps_match else None,
                                 "loop": bool(re.search(r'"loop"\s*:\s*true', item))}))
    return rows


def parse_spriteframes(text: str) -> dict[str, dict]:
    """Return the last serialized record for each animation name."""
    return {name: value for name, value in _animation_rows(text)}


def _node_paths(sections: list[dict]) -> dict[int, str]:
    paths = {}
    seen_root = False
    for index, section in enumerate(sections):
        if section["kind"] != "node":
            continue
        attrs = section["attrs"]
        name = str(decode_value(attrs.get("name", '""')))
        parent = str(decode_value(attrs.get("parent", '"."')))
        if not seen_root and parent in {"", "."}:
            paths[index] = "."
            seen_root = True
        elif parent in {"", "."}:
            paths[index] = name
        else:
            prefix = parent.strip("./")
            paths[index] = f"{prefix}/{name}" if prefix else name
    return paths


def _read_contract(path: Path) -> dict:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_CONTRACT_BYTES:
        raise ValueError("contract must be a regular JSON file no larger than 1 MiB")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("schemaVersion") != 1 or set(data) - {"schemaVersion", "animations"}:
        raise ValueError("contract requires schemaVersion 1 and only an animations object")
    if not isinstance(data.get("animations"), dict):
        raise ValueError("contract animations must be an object")
    for name, expected in data["animations"].items():
        if not isinstance(name, str) or not name or not isinstance(expected, dict):
            raise ValueError("contract animation entries must map nonempty names to objects")
        if set(expected) - {"frames", "fps", "fpsTolerance"} or not ("frames" in expected or "fps" in expected):
            raise ValueError(f"contract animation {name!r} supports frames, fps, and fpsTolerance")
        if "frames" in expected and (type(expected["frames"]) is not int or expected["frames"] < 0):
            raise ValueError(f"contract frame count for {name!r} must be a nonnegative integer")
        if "fps" in expected and (type(expected["fps"]) not in (int, float) or
                                  not math.isfinite(expected["fps"]) or not 0 <= expected["fps"] <= 240):
            raise ValueError(f"contract FPS for {name!r} must be finite and from 0 to 240")
        tolerance = expected.get("fpsTolerance", 0.01)
        if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or not 0 <= tolerance <= 240:
            raise ValueError(f"contract FPS tolerance for {name!r} must be finite and from 0 to 240")
    return data["animations"]


def _check_contract(identity: str, text: str, animations: dict, contract: dict) -> list[dict]:
    findings = []
    rows = _animation_rows(text)
    names = [name for name, _ in rows]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    for name in duplicates:
        findings.append(finding("DuplicateSpriteFramesAnimation", identity, "error",
                                f"SpriteFrames resource declares animation {name!r} more than once", animation=name))
    if not animations:
        findings.append(finding("InvalidSpriteFramesResource", identity, "error",
                                "resource has no parseable animations array"))
    for name, expected in contract.items():
        actual = animations.get(name)
        if actual is None:
            findings.append(finding("MissingContractAnimation", identity, "error",
                                    f"contract animation {name!r} is absent from SpriteFrames"))
            continue
        if "frames" in expected and actual["frames"] != expected["frames"]:
            findings.append(finding("FrameCountMismatch", identity, "error",
                                    f"animation {name!r} has {actual['frames']} frames; contract expects {expected['frames']}",
                                    animation=name, actual=actual["frames"], expected=expected["frames"]))
        tolerance = float(expected.get("fpsTolerance", 0.01))
        if "fps" in expected and (actual["fps"] is None or abs(actual["fps"] - expected["fps"]) > tolerance):
            findings.append(finding("AnimationFpsMismatch", identity, "error",
                                    f"animation {name!r} FPS differs from contract", animation=name,
                                    actual=actual["fps"], expected=expected["fps"], tolerance=tolerance))
    return findings


def _string_values(raw: str) -> list[str]:
    values = []
    for match in re.finditer(r'&?("(?:\\.|[^"\\])*")', raw):
        decoded = decode_value(match.group(1))
        if isinstance(decoded, str):
            values.append(decoded)
    return values


def _block_after(text: str, start: int, opening: str, closing: str) -> str | None:
    begin = text.find(opening, start)
    if begin < 0:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(begin, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return text[begin:index + 1]
    return None


def _animation_track_records(section: dict) -> list[dict]:
    body = section.get("body", "")
    tracks = []
    for match in re.finditer(r'tracks/(\d+)/path\s*=\s*NodePath\("((?:\\.|[^"\\])*)"\)', body):
        index = match.group(1)
        target = str(decode_value('"' + match.group(2) + '"'))
        key_match = re.search(rf"tracks/{re.escape(index)}/keys\s*=\s*\{{", body[match.end():])
        values = []
        if key_match:
            block_start = match.end() + key_match.start()
            block = _block_after(body, block_start, "{", "}") or ""
            values = _string_values(array_field(block, "values") or "")
        tracks.append({"track": int(index), "target": target, "values": values})
    return tracks


def audit(root: Path, resources: list[str], scenes: list[str], contract_path: Path | None, max_files: int) -> dict:
    files = walk_project(root, {".tscn", ".tres"}, max_files=max_files)
    resource_paths: dict[str, Path] = {}
    parsed: dict[str, dict] = {}
    source_texts: dict[str, str] = {}
    findings: list[dict] = []
    if resources:
        for value in resources:
            path = resolve_res(root, value if value.startswith("res://") else "res://" + value, must_exist=True)
            identity = "res://" + relpath(root, path)
            text = read_text(path)
            resource_paths[identity] = path
            source_texts[identity] = text
            parsed[identity] = parse_spriteframes(text)
    else:
        for path in files:
            if path.suffix.lower() != ".tres":
                continue
            text = read_text(path)
            header = next((section for section in parse_sections(text) if section["kind"] == "gd_resource"), None)
            if header and decode_value(header["attrs"].get("type", '""')) == "SpriteFrames":
                identity = "res://" + relpath(root, path)
                resource_paths[identity] = path
                source_texts[identity] = text
                parsed[identity] = parse_spriteframes(text)

    if not parsed and not scenes:
        findings.append(finding("NoSpriteFramesResources", "", "error", "no SpriteFrames resources were found"))
    contract = _read_contract(contract_path) if contract_path else {}
    scene_paths = []
    if scenes:
        for value in scenes:
            scene_paths.append(resolve_res(root, value if value.startswith("res://") else "res://" + value, must_exist=True))
    else:
        scene_paths = [path for path in files if path.suffix.lower() == ".tscn"]

    consumers = []
    for scene in scene_paths:
        text = read_text(scene)
        ext = parse_ext_resources(text)
        sections = parse_sections(text)
        node_paths = _node_paths(sections)
        scene_rel = relpath(root, scene)
        local_spriteframes = {}
        animation_sections = []
        for section in sections:
            if section["kind"] == "sub_resource":
                resource_type = str(decode_value(section["attrs"].get("type", '""')))
                identity = str(decode_value(section["attrs"].get("id", '""')))
                if resource_type == "SpriteFrames":
                    key = f"res://{scene_rel}::{identity}"
                    local_spriteframes[identity] = key
                    parsed[key] = parse_spriteframes(section.get("body", ""))
                    source_texts[key] = section.get("body", "")
                elif resource_type == "Animation":
                    animation_sections.append(section)

        node_resources = {}
        default_animations = []
        player_nodes = []
        for index, section in enumerate(sections):
            if section["kind"] != "node":
                continue
            node_path = node_paths.get(index, ".")
            node_type = str(decode_value(section["attrs"].get("type", '""')))
            props = section_properties(section)
            if node_type == "AnimationPlayer":
                player_nodes.append({"path": node_path, "rootNode": props.get("root_node", ".."),
                                     "libraries": str(props.get("libraries", ""))})
            if node_type not in {"AnimatedSprite2D", "AnimatedSprite3D"}:
                continue
            raw = str(props.get("sprite_frames", ""))
            identity = _resource_id(raw)
            resource_identity = None
            if identity and raw.lstrip().startswith("SubResource"):
                resource_identity = local_spriteframes.get(identity)
            elif identity and identity in ext:
                resource = ext[identity]
                if resource.startswith("res://"):
                    try:
                        resource_path = resolve_res(root, resource, must_exist=True)
                        resource_identity = "res://" + relpath(root, resource_path)
                        if resource_identity not in parsed:
                            resource_text = read_text(resource_path)
                            resource_paths[resource_identity] = resource_path
                            source_texts[resource_identity] = resource_text
                            parsed[resource_identity] = parse_spriteframes(resource_text)
                    except (OSError, ValueError) as exc:
                        findings.append(finding("MissingSpriteFramesResource", scene_rel, "error", str(exc),
                                                nodePath=node_path, resource=resource))
            if resource_identity:
                node_resources[node_path] = resource_identity
                default = props.get("animation")
                if isinstance(default, str) and default:
                    default_animations.append((node_path, resource_identity, default))
            elif raw and raw not in {"", "null"}:
                findings.append(finding("UnresolvedSpriteFramesReference", scene_rel, "error",
                                        f"SpriteFrames reference on {node_path!r} could not be resolved",
                                        nodePath=node_path, reference=raw))

        for node_path, resource_identity, name in default_animations:
            if name not in parsed.get(resource_identity, {}):
                findings.append(finding("MissingDefaultAnimation", scene_rel, "error",
                                        f"node {node_path!r} selects absent animation {name!r}",
                                        resource=resource_identity, animation=name))

        player_tracks = []
        for animation in animation_sections:
            animation_id = str(decode_value(animation["attrs"].get("id", '""')))
            for player in player_nodes:
                if player["libraries"]:
                    library_ids = re.findall(r'SubResource\(\s*"([^"]+)"\s*\)', player["libraries"])
                    declared_animation_ids = set()
                    by_id = {str(decode_value(item["attrs"].get("id", '""'))): item
                             for item in sections if item["kind"] == "sub_resource"}
                    for library_id in library_ids:
                        resource = by_id.get(library_id)
                        if resource and str(decode_value(resource["attrs"].get("type", '""'))) == "AnimationLibrary":
                            declared_animation_ids.update(re.findall(r'SubResource\(\s*"([^"]+)"\s*\)', resource.get("body", "")))
                        elif library_id in by_id:
                            declared_animation_ids.add(library_id)
                    if declared_animation_ids and animation_id not in declared_animation_ids:
                        continue
                for track in _animation_track_records(animation):
                    if ":" not in track["target"] or track["target"].rsplit(":", 1)[1] != "animation":
                        continue
                    target_node = track["target"].rsplit(":", 1)[0]
                    try:
                        root_node = player["rootNode"]
                        if not isinstance(root_node, str):
                            root_node = str(root_node)
                        root_path = normalize_node_path(player["path"], root_node)
                        target_path = normalize_node_path(root_path, target_node)
                    except ValueError:
                        continue
                    resource_identity = node_resources.get(target_path)
                    if not resource_identity:
                        continue
                    for name in track["values"]:
                        player_tracks.append({"playerNode": player["path"], "targetNode": target_path,
                                              "resource": resource_identity, "animation": name,
                                              "track": track["track"]})
                        if name not in parsed.get(resource_identity, {}):
                            findings.append(finding("AnimationPlayerNameMismatch", scene_rel, "error",
                                                    f"AnimationPlayer track targets absent SpriteFrames animation {name!r}",
                                                    playerNode=player["path"], targetNode=target_path,
                                                    resource=resource_identity, animation=name))

        script_animation_checks = []
        for index, section in enumerate(sections):
            if section["kind"] != "node":
                continue
            node_path = node_paths.get(index, ".")
            resource_identity = node_resources.get(node_path)
            script_raw = section["attrs"].get("script", "")
            script_id = _resource_id(script_raw)
            script_path = ext.get(script_id, "") if script_id else ""
            if not resource_identity or not script_path.startswith("res://"):
                continue
            try:
                resolved_script = resolve_res(root, script_path, must_exist=True)
                script_text = read_text(resolved_script)
            except (OSError, ValueError):
                continue
            for match in re.finditer(r'\b(?:play|play_backwards|play_forward)\s*\(\s*&?("(?:\\.|[^"\\])*")', script_text):
                name = str(decode_value(match.group(1)))
                script_animation_checks.append({"nodePath": node_path, "animation": name,
                                                "resource": resource_identity})
                if name not in parsed.get(resource_identity, {}):
                    findings.append(finding("ScriptAnimationNameMismatch", relpath(root, resolved_script), "error",
                                            f"script requests absent SpriteFrames animation {name!r}",
                                            scene=scene_rel, nodePath=node_path, animation=name,
                                            resource=resource_identity))

        consumers.append({"scene": scene_rel, "spriteFramesNodes": node_resources,
                          "defaultAnimations": [{"nodePath": node, "resource": resource, "animation": name}
                                                for node, resource, name in default_animations],
                          "animationPlayerTracks": player_tracks,
                          "scriptAnimationChecks": script_animation_checks})

    if not parsed:
        findings.append(finding("NoSpriteFramesResources", "", "error", "no SpriteFrames resources were found"))
    for identity, animations in sorted(parsed.items()):
        findings.extend(_check_contract(identity, source_texts.get(identity, ""), animations, contract))
    return {"findings": findings,
            "resources": [{"path": identity, "animations": animations}
                          for identity, animations in sorted(parsed.items())],
            "consumers": consumers, "contractAnimationCount": len(contract)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--resource", action="append", default=[], help="SpriteFrames .tres res:// path; repeatable")
    parser.add_argument("--scene", action="append", default=[], help="consumer .tscn res:// path; repeatable")
    parser.add_argument("--contract", type=Path, help="optional v1 JSON expected animation frame/FPS contract")
    parser.add_argument("--max-files", type=int, default=20_000)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.max_files <= 50_000:
            raise ValueError("--max-files must be from 1 to 50000")
        root = project_root(args.project)
        report = audit(root, args.resource, args.scene, args.contract, args.max_files)
        return finish("SpriteFramesSyncValidator", report["findings"], args.text,
                      project=str(root), resources=report["resources"], consumers=report["consumers"],
                      contractAnimationCount=report["contractAnimationCount"],
                      limitations=["Frame/FPS expectations are supplied by an explicit JSON contract because scene files do not store authorial SpriteFrames frame-count/FPS targets.",
                                   "Checks serialized AnimatedSprite defaults, literal AnimationPlayer tracks targeting :animation, and direct literal play calls in scripts attached to AnimatedSprite nodes; runtime-generated animation names remain unverified."])
    except (OSError, ValueError, TypeError, json.JSONDecodeError, RecursionError) as exc:
        return finish("SpriteFramesSyncValidator", [finding("SetupError", str(args.project), "error", str(exc))], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
