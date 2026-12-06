"""Estimate static Godot material/shader pipeline variants for a selected renderer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from .common import finish, finding, read_text
from .godot_project import (decode_value, parse_ext_resources, parse_sections, project_root,
                            relpath, resolve_res, section_properties, walk_project)

MATERIAL_TYPES = {"StandardMaterial3D", "StandardMaterial2D", "CanvasItemMaterial", "ShaderMaterial"}
VARIANT_DEFAULTS = {
    "transparency": "0", "blend_mode": "0", "depth_draw_mode": "0", "cull_mode": "0",
    "shading_mode": "1", "alpha_scissor_threshold": "0", "alpha_antialiasing_mode": "0",
    "depth_prepass": "false", "no_depth_test": "false", "vertex_color_use_as_albedo": "false",
    "billboard_mode": "0", "fixed_size": "false", "disable_receive_shadows": "false",
}
FEATURES = ("normal_enabled", "rim_enabled", "clearcoat_enabled", "anisotropy_enabled",
            "ao_enabled", "emission_enabled", "proximity_fade_enabled", "distance_fade_enabled",
            "refraction_enabled", "height_enabled", "subsurf_scatter_enabled")
TEXTURES = ("albedo_texture", "normal_texture", "roughness_texture", "metallic_texture",
            "emission_texture", "ao_texture", "heightmap_texture")


def _resource_id(raw: str) -> str | None:
    match = re.search(r'(?:SubResource|ExtResource)\(\s*"([^"]+)"\s*\)', raw)
    return match.group(1) if match else None


def _is_enabled(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return bool(value) and str(value).lower() not in {"false", "null", "nil", "0", ""}


def _shader_modes(root: Path, text: str, ext: dict[str, str], local_shaders: dict[str, str] | None = None) -> str:
    shader_value = None
    for section in parse_sections(text):
        if section["kind"] in {"resource", "sub_resource"}:
            props = section_properties(section)
            if "shader" in props:
                shader_value = str(props["shader"])
                break
    if shader_value:
        identity = _resource_id(shader_value)
        shader_path = ext.get(identity, "") if identity else ""
        if identity and local_shaders and identity in local_shaders:
            text = local_shaders[identity]
        elif shader_path.startswith("res://"):
            try:
                source = resolve_res(root, shader_path, must_exist=True)
                text = read_text(source)
            except (OSError, ValueError):
                return "unresolved-shader"
    modes = []
    for match in re.finditer(r"\brender_mode\s+([^;]+);", text):
        modes.extend(token.strip() for token in match.group(1).split(",") if token.strip())
    shader_type = re.search(r"\bshader_type\s+(\w+)\s*;", text)
    return (shader_type.group(1) if shader_type else "") + ":" + ",".join(sorted(set(modes)))


def _material_signature(material_type: str, props: dict, renderer: str, shader_mode: str) -> dict:
    if material_type in {"StandardMaterial3D", "StandardMaterial2D", "CanvasItemMaterial"}:
        state = {key: str(props.get(key, default)) for key, default in VARIANT_DEFAULTS.items()}
        state["enabledFeatures"] = sorted(name for name in FEATURES if _is_enabled(props.get(name, False)))
        state["textureFeatures"] = sorted(name for name in TEXTURES if _is_enabled(props.get(name, "")))
    else:
        state = {"shaderMode": shader_mode}
    return {"renderer": renderer, "materialType": material_type, **state}


def collect_materials(root: Path, max_files: int) -> tuple[list[dict], list[dict], list[dict]]:
    files = walk_project(root, {".tscn", ".tres", ".gdshader", ".shader"}, max_files=max_files)
    materials: list[dict] = []
    findings: list[dict] = []
    scene_materials = []
    for path in files:
        rel = relpath(root, path)
        try:
            text = read_text(path)
        except (OSError, ValueError) as exc:
            findings.append(finding("UnreadableShaderSource", rel, "info", str(exc)))
            continue
        if path.suffix.lower() in {".gdshader", ".shader"}:
            if re.search(r"\bshader_type\s+\w+\s*;", text):
                materials.append({"path": rel, "id": "shader", "type": "Shader", "props": {},
                                 "shaderMode": _shader_modes(root, text, {})})
            continue
        ext = parse_ext_resources(text)
        sections = parse_sections(text)
        local_shaders = {}
        for item in sections:
            if item["kind"] == "sub_resource" and str(decode_value(item["attrs"].get("type", '\"\"'))) == "Shader":
                item_id = str(decode_value(item["attrs"].get("id", '\"\"')))
                code = section_properties(item).get("code", "")
                if isinstance(code, str):
                    local_shaders[item_id] = code
        local_rows = []
        header_type = ""
        for section in sections:
            if section["kind"] == "gd_resource":
                header_type = str(decode_value(section["attrs"].get("type", '""')))
            material_type = str(decode_value(section["attrs"].get("type", '""'))) if section["kind"] == "sub_resource" else ""
            if section["kind"] == "resource" and header_type in MATERIAL_TYPES:
                material_type = header_type
            if material_type not in MATERIAL_TYPES:
                continue
            props = section_properties(section)
            row = {"path": rel, "id": str(decode_value(section["attrs"].get("id", '"resource"'))),
                   "type": material_type, "props": props,
                   "shaderMode": _shader_modes(root, section.get("body", ""), ext, local_shaders)}
            materials.append(row)
            local_rows.append(row)
        if path.suffix.lower() == ".tscn" and local_rows:
            scene_materials.append({"scene": rel, "materials": local_rows})
    return materials, scene_materials, findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--renderer", choices=("forward_plus", "mobile", "compatibility"), default="forward_plus")
    parser.add_argument("--warn-over", type=int, default=64, help="warn when estimated unique variants exceed this count")
    parser.add_argument("--max-files", type=int, default=20_000)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.warn_over <= 100_000 or not 1 <= args.max_files <= 50_000:
            raise ValueError("warn budget must be 1..100000 and max files 1..50000")
        root = project_root(args.project)
        materials, scene_materials, findings = collect_materials(root, args.max_files)
        signatures: dict[str, dict] = {}
        material_rows = []
        for row in materials:
            signature = _material_signature(row["type"], row["props"], args.renderer, row["shaderMode"])
            key = json.dumps(signature, sort_keys=True, separators=(",", ":"))
            signatures.setdefault(key, signature)
            material_rows.append({"path": row["path"], "resourceId": row["id"], "type": row["type"],
                                  "signature": signature})
        unique = len(signatures)
        if unique > args.warn_over:
            findings.append(finding("PipelineVariantBudgetExceeded", "", "warning",
                                    f"static estimate is {unique} unique material/shader pipeline signatures (budget {args.warn_over})",
                                    estimate=unique, budget=args.warn_over))
        scene_reports = []
        for scene in scene_materials:
            scene_signatures = {json.dumps(_material_signature(item["type"], item["props"], args.renderer,
                                                               item["shaderMode"]), sort_keys=True)
                                for item in scene["materials"]}
            scene_reports.append({"scene": scene["scene"], "materialCount": len(scene["materials"]),
                                  "uniqueSignatureEstimate": len(scene_signatures)})
        return finish("ShaderPipelineBudgetChecker", findings, args.text, project=str(root),
                      renderer=args.renderer, materialCount=len(materials), uniqueVariantEstimate=unique,
                      budget=args.warn_over, signatures=[signatures[key] for key in sorted(signatures)],
                      materials=material_rows, scenes=scene_reports,
                      limitations=["Static lower-bound estimate from serialized material features and shader render_mode; it is not an engine/GPU pipeline compile count.",
                                   "Runtime-created materials, renderer/device capabilities, shader includes and engine-version variant rules are not evaluated."])
    except (OSError, ValueError) as exc:
        return finish("ShaderPipelineBudgetChecker", [finding("SetupError", str(args.project), "error", str(exc))], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
