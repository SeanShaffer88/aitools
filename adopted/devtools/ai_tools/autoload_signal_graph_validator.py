"""Validate literal Godot node paths, scene connections, and autoload wiring."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

from .common import finish, finding, read_text
from .godot_project import (decode_value, parse_ext_resources, parse_sections, parse_settings,
                            project_root, relpath, resolve_res, walk_project)

NODE_PATH_RE = re.compile(r'NodePath\(\s*("(?:\\.|[^"\\])*")\s*\)')
SCRIPT_NODE_RE = re.compile(r'\$\s*(?:"((?:\\.|[^"\\])*)"|([A-Za-z0-9_./%]+))')
GET_NODE_RE = re.compile(r'\bget_node(?:_or_null)?\s*\(\s*"((?:\\.|[^"\\])*)"')
ONREADY_RE = re.compile(r'@onready\s+var\s+([A-Za-z_]\w*)[^\n=]*=\s*(?:\$\s*(?:"((?:\\.|[^"\\])*)"|([A-Za-z0-9_./%]+))|get_node(?:_or_null)?\s*\(\s*"((?:\\.|[^"\\])*)"\))')
METHOD_RE = re.compile(r'^\s*func\s+([A-Za-z_]\w*)\s*\(', re.M)


def normalize_node_path(base: str, target: str) -> str:
    if not isinstance(target, str) or not target.strip():
        raise ValueError("empty node path")
    raw = target.strip().replace("\\", "/")
    if raw.startswith("res://"):
        raise ValueError("resource path is not a NodePath")
    parts = [] if base in {"", "."} else [part for part in base.split("/") if part]
    if raw.startswith("/"):
        raw = raw.lstrip("/")
        if raw.startswith("root/"):
            raw = raw[5:]
        elif raw == "root":
            raw = "."
        parts = []
    for part in raw.split("/"):
        if part in {"", "."}:
            continue
        if part == "..":
            if not parts:
                raise ValueError("NodePath escapes the scene root")
            parts.pop()
        else:
            parts.append(part)
    return "/".join(parts) if parts else "."


def _path_under(prefix: str, local: str) -> str:
    if not prefix:
        return local
    return prefix if local == "." else prefix + "/" + local


def _node_path_for(name: str, parent: str) -> str:
    if parent in {"", "."}:
        return name
    normalized = normalize_node_path(".", parent)
    return name if normalized == "." else normalized + "/" + name


def expand_scene(root: Path, scene: Path, *, prefix: str = "", depth: int = 0,
                 stack: tuple[Path, ...] = (), context_scene: Path | None = None) -> tuple[set[str], list[dict], list[dict], list[dict]]:
    if context_scene is None:
        context_scene = scene
    if depth > 16:
        raise ValueError("scene instance nesting exceeds 16 levels")
    scene = scene.resolve(strict=True)
    if scene in stack:
        raise ValueError("cyclic scene instance chain detected")
    text = read_text(scene)
    sections = parse_sections(text)
    ext = parse_ext_resources(text)
    nodes: set[str] = {prefix or "."}
    scripts: list[dict] = []
    connections: list[dict] = []
    instances: list[tuple[str, Path]] = []
    node_rows = [section for section in sections if section["kind"] == "node"]
    local_paths: dict[str, str] = {}
    for section in node_rows:
        attrs = section["attrs"]
        name = str(decode_value(attrs.get("name", '""')))
        parent = str(decode_value(attrs.get("parent", '"."')))
        local = "." if parent in {"", "."} and not local_paths else _node_path_for(name, parent)
        # The first [node] is the scene root even when it is explicitly named.
        if not local_paths and parent in {"", "."}:
            local = "."
        full = _path_under(prefix, local)
        local_paths[name] = local
        nodes.add(full)
        script_ref = attrs.get("script")
        if script_ref:
            match = re.search(r'ExtResource\(\s*"([^"]+)"\s*\)', script_ref)
            if match and match.group(1) in ext:
                try:
                    script_path = resolve_res(root, str(decode_value(ext[match.group(1)])), must_exist=True)
                    scripts.append({"path": script_path, "relative": relpath(root, script_path),
                                    "nodePath": full, "scene": relpath(root, scene),
                                    "sceneContext": relpath(root, context_scene)})
                except (OSError, ValueError) as exc:
                    scripts.append({"path": None, "relative": str(decode_value(ext[match.group(1)])),
                                    "nodePath": full, "scene": relpath(root, scene),
                                    "sceneContext": relpath(root, context_scene), "error": str(exc)})
        instance_ref = attrs.get("instance")
        if instance_ref:
            match = re.search(r'ExtResource\(\s*"([^"]+)"\s*\)', instance_ref)
            if match and match.group(1) in ext:
                value = str(decode_value(ext[match.group(1)]))
                try:
                    instance_path = resolve_res(root, value, must_exist=True)
                    instances.append((full, instance_path))
                except (OSError, ValueError) as exc:
                    scripts.append({"path": None, "relative": value, "nodePath": full,
                                    "scene": relpath(root, scene), "sceneContext": relpath(root, context_scene),
                                    "error": f"instance: {exc}"})
        body = section.get("body", "")
        for node_match in NODE_PATH_RE.finditer(body):
            target = str(decode_value(node_match.group(1)))
            try:
                resolved = normalize_node_path(local, target)
                # Expand local to full prefix before lookup after all nested nodes are known.
                connections.append({"kind": "nodepath", "from": _path_under(prefix, local),
                                    "target": _path_under(prefix, resolved),
                                    "path": relpath(root, context_scene),
                                    "sourceScene": relpath(root, scene)})
            except ValueError as exc:
                connections.append({"kind": "invalid-nodepath", "target": target,
                                    "path": relpath(root, context_scene),
                                    "sourceScene": relpath(root, scene), "error": str(exc)})

    for section in sections:
        if section["kind"] == "connection":
            attrs = section["attrs"]
            source = str(decode_value(attrs.get("from", '"."')))
            target = str(decode_value(attrs.get("to", '"."')))
            try:
                source_path = _path_under(prefix, normalize_node_path(".", source))
                target_path = _path_under(prefix, normalize_node_path(".", target))
                connections.append({"kind": "signal", "from": source_path, "to": target_path,
                                   "signal": str(decode_value(attrs.get("signal", '""'))),
                                   "method": str(decode_value(attrs.get("method", '""'))),
                                   "path": relpath(root, context_scene),
                                   "sourceScene": relpath(root, scene)})
            except ValueError as exc:
                connections.append({"kind": "invalid-signal-path", "path": relpath(root, context_scene),
                                    "sourceScene": relpath(root, scene), "error": str(exc)})

    # A node may be referenced before it is declared in malformed text; derive the complete path set first.
    for instance_prefix, child_scene in instances:
        child_nodes, child_scripts, child_connections, _ = expand_scene(
            root, child_scene, prefix=instance_prefix, depth=depth + 1,
            stack=(*stack, scene), context_scene=context_scene)
        nodes.update(child_nodes)
        scripts.extend(child_scripts)
        connections.extend(child_connections)
    return nodes, scripts, connections, [{"path": relpath(root, scene),
                                          "sceneContext": relpath(root, context_scene),
                                          "nodeCount": len(nodes)}]


def _script_node_refs(text: str) -> list[tuple[str, int]]:
    cleaned = re.sub(r"(?m)^\s*#.*$", "", text)
    found = []
    for match in SCRIPT_NODE_RE.finditer(cleaned):
        target = match.group(1) or match.group(2) or ""
        found.append((target, cleaned.count("\n", 0, match.start()) + 1))
    for match in GET_NODE_RE.finditer(cleaned):
        found.append((match.group(1), cleaned.count("\n", 0, match.start()) + 1))
    return found


def audit(root: Path, max_files: int) -> dict:
    files = walk_project(root, {".tscn", ".gd", ".cs"}, max_files=max_files)
    settings = parse_settings(read_text(root / "project.godot"))
    autoload_settings = settings.get("autoload", {})
    autoloads: dict[str, str] = {}
    findings: list[dict] = []
    for name, raw_value in sorted(autoload_settings.items()):
        value = str(raw_value).removeprefix("*")
        autoloads[name] = value
        try:
            resolve_res(root, value, must_exist=True)
        except (OSError, ValueError) as exc:
            findings.append(finding("MissingAutoload", "project.godot", "error",
                                    f"autoload {name!r} has an unresolved path: {exc}", autoload=name))

    scenes = [path for path in files if path.suffix.lower() == ".tscn"]
    main_scene = settings.get("application", {}).get("run/main_scene")
    if isinstance(main_scene, str) and main_scene:
        try:
            main_path = resolve_res(root, main_scene, must_exist=True)
            if main_path.suffix.lower() == ".tscn" and main_path not in scenes:
                scenes.append(main_path)
        except (OSError, ValueError) as exc:
            findings.append(finding("MissingMainScene", "project.godot", "error", str(exc)))
    graph_nodes = {}
    all_scripts: list[dict] = []
    all_connections: list[dict] = []
    scene_records = []
    for scene in sorted(set(scenes)):
        try:
            nodes, scripts, connections, records = expand_scene(root, scene)
            scene_records.extend(records)
            graph_nodes[relpath(root, scene)] = nodes
            all_scripts.extend(scripts)
            all_connections.extend(connections)
        except (OSError, ValueError) as exc:
            findings.append(finding("SceneGraphError", relpath(root, scene), "error", str(exc)))

    # Resolve scene signal connections and serialized NodePath exports.
    for item in all_connections:
        if item["kind"] in {"invalid-nodepath", "invalid-signal-path"}:
            findings.append(finding("InvalidNodePath", item["path"], "error",
                                    item.get("error", "invalid NodePath"), target=item.get("target")))
            continue
        scene = item["path"]
        nodes = graph_nodes.get(scene, set())
        if item["kind"] == "nodepath":
            if item["target"] not in nodes:
                findings.append(finding("UnresolvedExportedNodePath", scene, "error",
                                        f"NodePath target {item['target']!r} is not in the scene/instance chain",
                                        target=item["target"]))
        elif item["kind"] == "signal":
            for role in ("from", "to"):
                if item[role] not in nodes:
                    findings.append(finding("UnresolvedSceneConnection", scene, "error",
                                            f"signal {item['signal']!r} {role} node {item[role]!r} is missing",
                                            signal=item["signal"], endpoint=role, nodePath=item[role]))
            target_scripts = [script for script in all_scripts
                              if script.get("sceneContext", script.get("scene")) == scene
                              and script.get("nodePath") == item["to"]]
            if item["method"] and target_scripts and not any(
                    script.get("path") and item["method"] in METHOD_RE.findall(read_text(script["path"]))
                    for script in target_scripts):
                findings.append(finding("MissingSignalMethod", scene, "warning",
                                        f"connection target method {item['method']!r} was not found on the target script",
                                        nodePath=item["to"], method=item["method"]))

    script_reports = []
    for script in all_scripts:
        context_scene = script.get("sceneContext", script["scene"])
        if script.get("error"):
            findings.append(finding("MissingSceneResource", context_scene, "error", script["error"],
                                    resource=script["relative"], sourceScene=script["scene"]))
            continue
        try:
            text = read_text(script["path"])
        except (OSError, ValueError) as exc:
            findings.append(finding("UnreadableScript", script["relative"], "info", str(exc)))
            continue
        methods = set(METHOD_RE.findall(text))
        references = []
        exported_nodepaths = []
        node_vars: dict[str, str] = {}
        for match in ONREADY_RE.finditer(text):
            target = next((value for value in match.groups()[1:] if value is not None), "")
            node_vars[match.group(1)] = target
        for target, line in _script_node_refs(text):
            if target.startswith("/") and target.split("/")[1:2] == ["root"]:
                singleton = target.split("/")[2] if len(target.split("/")) > 2 else ""
                if singleton in autoloads:
                    continue
            try:
                resolved = normalize_node_path(script["nodePath"], target)
                references.append({"target": target, "resolved": resolved, "line": line})
                if resolved not in graph_nodes.get(context_scene, set()):
                    findings.append(finding("UnresolvedScriptNodePath", script["relative"], "error",
                                            f"literal node path {target!r} does not resolve in {context_scene}",
                                            line=line, target=target, owner=script["nodePath"],
                                            sourceScene=script["scene"]))
            except ValueError as exc:
                findings.append(finding("InvalidScriptNodePath", script["relative"], "error", str(exc),
                                        line=line, target=target))
        for line_number, source_line in enumerate(text.splitlines(), 1):
            if not re.match(r"^\s*@export\s+var\s+[A-Za-z_]\w*\s*:\s*NodePath\b", source_line):
                continue
            path_match = NODE_PATH_RE.search(source_line)
            if path_match:
                target = str(decode_value(path_match.group(1)))
            else:
                string_match = re.search(r'=\s*("(?:\\.|[^"\\])*")', source_line)
                if not string_match:
                    continue
                target = str(decode_value(string_match.group(1)))
            if target.startswith("/root/"):
                continue
            try:
                resolved = normalize_node_path(script["nodePath"], target)
                exported_nodepaths.append({"target": target, "resolved": resolved, "line": line_number})
                if resolved not in graph_nodes.get(context_scene, set()):
                    findings.append(finding("UnresolvedExportedNodePath", script["relative"], "error",
                                            f"exported NodePath {target!r} does not resolve in {context_scene}",
                                            line=line_number, target=target, owner=script["nodePath"],
                                            sourceScene=script["scene"]))
            except ValueError as exc:
                findings.append(finding("InvalidExportedNodePath", script["relative"], "error", str(exc),
                                        line=line_number, target=target))
        # Autoload paths used by explicit /root references are checked separately from arbitrary Node paths.
        for match in re.finditer(r'"/(?:root)/([A-Za-z_]\w*)(?:/[^" ]*)?"', text):
            name = match.group(1)
            if name not in autoloads:
                findings.append(finding("UnresolvedAutoloadReference", script["relative"], "warning",
                                        f"/root/{name} is not declared in project.godot [autoload]"))
        script_reports.append({"path": script["relative"], "scene": context_scene,
                               "sourceScene": script["scene"], "ownerNode": script["nodePath"],
                               "nodePathsChecked": references, "exportedNodePathsChecked": exported_nodepaths,
                               "methods": sorted(methods)})

    # A declared autoload used as a global identifier remains valid only when its script exists.
    autoload_uses = []
    for path in files:
        if path.suffix.lower() != ".gd":
            continue
        text = read_text(path)
        for name in autoloads:
            if re.search(r"\b" + re.escape(name) + r"\s*\.", text):
                autoload_uses.append({"name": name, "path": relpath(root, path)})
    return {"findings": findings, "autoloads": autoloads, "autoloadUses": autoload_uses,
            "scenes": scene_records, "scriptBindings": script_reports,
            "sceneConnectionsChecked": sum(item["kind"] == "signal" for item in all_connections),
            "sceneNodePathsChecked": sum(item["kind"] == "nodepath" for item in all_connections)}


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
        return finish("AutoloadSignalGraphValidator", report["findings"], args.text,
                      project=str(root), **{key: value for key, value in report.items() if key != "findings"},
                      limitations=["Static literal-path analysis; dynamic get_node calls, code-generated autoloads, editor plugins, inherited script logic and custom signal types remain unverified.",
                                   "Scene instance chains are expanded to a bounded depth of 16; scripts are inspected only when attached to a scanned scene node."])
    except (OSError, ValueError) as exc:
        return finish("AutoloadSignalGraphValidator", [finding("SetupError", str(args.project), "error", str(exc))], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
