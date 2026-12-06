"""Checked-in Blender-side inspection/export bridge. Invoked with --disable-autoexec."""
import json
import math
import os
import sys
import traceback

import bpy
import bmesh


def write_result(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)


def axis_value(scene, key):
    value = scene.get(key)
    return str(value).strip().upper() if value is not None else None


def inspect_scene(config):
    findings = []
    meshes = 0
    non_manifold_total = 0
    transforms = []
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            meshes += 1
            scale = tuple(float(v) for v in obj.scale)
            if any(abs(v - 1.0) > 0.0001 for v in scale):
                findings.append({"code": "UnappliedScale", "severity": "warning", "object": obj.name,
                                 "scale": list(scale), "message": "mesh object scale is not unit scale"})
            if obj.rotation_mode == "QUATERNION":
                rotation = tuple(float(v) for v in obj.rotation_quaternion)
                rotated = abs(abs(rotation[0]) - 1.0) > 0.0001 or any(abs(v) > 0.0001 for v in rotation[1:])
            else:
                rotation = tuple(float(v) for v in obj.rotation_euler)
                rotated = any(abs(v) > 0.0001 for v in rotation)
            if rotated:
                findings.append({"code": "UnappliedRotation", "severity": "warning", "object": obj.name,
                                 "rotation": list(rotation), "message": "mesh object rotation is not applied"})
            polygons = list(obj.data.polygons)
            slots = len(obj.material_slots)
            if polygons and (slots == 0 or any(poly.material_index >= slots for poly in polygons)):
                findings.append({"code": "MissingMaterialSlot", "severity": "warning", "object": obj.name,
                                 "polygonCount": len(polygons), "materialSlots": slots,
                                 "message": "one or more mesh polygons have no valid material slot"})
            bm = bmesh.new()
            try:
                bm.from_mesh(obj.data)
                bad_edges = sum(1 for edge in bm.edges if not edge.is_manifold)
            finally:
                bm.free()
            if bad_edges:
                non_manifold_total += bad_edges
                findings.append({"code": "NonManifoldMesh", "severity": "warning", "object": obj.name,
                                 "nonManifoldEdgeCount": bad_edges,
                                 "message": "mesh has boundary, wire, or otherwise non-manifold edges"})
    actions = []
    if meshes == 0:
        findings.append({"code": "NoMeshObjects", "severity": "warning", "message": "scene contains no mesh objects"})
    for action in bpy.data.actions:
        name = action.name or ""
        actions.append(name)
        if not name.strip() or name.casefold() == "action" or name.casefold().startswith("action."):
            findings.append({"code": "UnnamedAnimation", "severity": "warning", "action": name,
                             "message": "animation action still has Blender's generic default name"})
    scene = bpy.context.scene
    unit_scale = float(scene.unit_settings.scale_length or 1.0)
    expected_scale = float(config.get("expectedUnitScale", 1.0))
    if abs(unit_scale - expected_scale) > max(0.0001, expected_scale * 0.0001):
        findings.append({"code": "UnitScaleMismatch", "severity": "warning", "actual": unit_scale,
                         "expected": expected_scale,
                         "message": "scene unit scale differs from the explicitly requested export scale"})
    expected_forward = config.get("expectedForwardAxis")
    expected_up = config.get("expectedUpAxis")
    actual_forward = axis_value(scene, "engine_forward_axis")
    actual_up = axis_value(scene, "engine_up_axis")
    if expected_forward or expected_up:
        if actual_forward is None or actual_up is None:
            findings.append({"code": "AxisConventionUndeclared", "severity": "info",
                             "message": "scene custom properties engine_forward_axis/engine_up_axis are absent; source convention cannot be compared"})
        elif (expected_forward and actual_forward != expected_forward) or (expected_up and actual_up != expected_up):
            findings.append({"code": "AxisConventionMismatch", "severity": "warning",
                             "actualForward": actual_forward, "actualUp": actual_up,
                             "expectedForward": expected_forward, "expectedUp": expected_up,
                             "message": "scene-declared axis convention differs from the requested engine profile"})
    return {"findings": findings, "meshCount": meshes, "nonManifoldEdgeCount": non_manifold_total,
            "actions": actions, "unitScale": unit_scale, "expectedUnitScale": expected_scale,
            "declaredForwardAxis": actual_forward, "declaredUpAxis": actual_up,
            "target": config.get("target")}


def cleanup_transforms():
    applied = []
    for obj in list(bpy.data.objects):
        if obj.type not in {"MESH", "ARMATURE", "CURVE", "SURFACE", "FONT"}:
            continue
        need_rotation = False
        if obj.rotation_mode == "QUATERNION":
            q = obj.rotation_quaternion
            need_rotation = abs(abs(q.w) - 1.0) > 0.0001 or any(abs(float(v)) > 0.0001 for v in q[1:])
        else:
            need_rotation = any(abs(float(v)) > 0.0001 for v in obj.rotation_euler)
        need_scale = any(abs(float(v) - 1.0) > 0.0001 for v in obj.scale)
        if not (need_rotation or need_scale):
            continue
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        applied.append(obj.name)
    return applied


def run_export(config):
    target = config.get("target")
    export_path = config.get("exportPath")
    if not export_path:
        return None
    os.makedirs(os.path.dirname(export_path), exist_ok=True)
    if target == "godot":
        if not hasattr(bpy.ops.export_scene, "gltf"):
            raise RuntimeError("Blender glTF exporter is unavailable")
        bpy.ops.export_scene.gltf(filepath=export_path, export_format="GLB", export_yup=True)
        return {"path": export_path, "format": "glb", "forwardAxis": "-Z", "upAxis": "Y",
                "unitScale": float(bpy.context.scene.unit_settings.scale_length or 1.0)}
    if target == "unity":
        if not hasattr(bpy.ops.export_scene, "fbx"):
            raise RuntimeError("Blender FBX exporter is unavailable")
        bpy.ops.export_scene.fbx(filepath=export_path, use_selection=False, axis_forward="-Z", axis_up="Y",
                                 apply_scale_options="FBX_SCALE_UNITS", bake_anim=True)
        return {"path": export_path, "format": "fbx", "forwardAxis": "-Z", "upAxis": "Y",
                "unitScale": float(bpy.context.scene.unit_settings.scale_length or 1.0)}
    raise RuntimeError("unsupported target export profile")


def reference_report():
    references = []
    def add(kind, value):
        if not value:
            return
        try:
            absolute = bpy.path.abspath(value)
        except Exception:
            absolute = value
        absolute = os.path.normpath(os.path.abspath(absolute))
        references.append({"kind": kind, "path": absolute, "exists": os.path.exists(absolute)})
    for library in bpy.data.libraries:
        add("blend-library", library.filepath)
    for image in bpy.data.images:
        if image.source == "FILE" and not image.packed_file:
            add("image", image.filepath)
    for sound in bpy.data.sounds:
        add("sound", sound.filepath)
    for clip in bpy.data.movieclips:
        add("movie-clip", clip.filepath)
    return {"references": references, "referenceCount": len(references)}


def main():
    config_path = sys.argv[sys.argv.index("--") + 1]
    with open(config_path, "r", encoding="utf-8") as stream:
        config = json.load(stream)
    result_path = config["resultPath"]
    try:
        mode = config.get("mode", "preflight")
        if mode == "references":
            report = {"schemaVersion": 1, "mode": mode, **reference_report()}
        else:
            report = {"schemaVersion": 1, "mode": mode, **inspect_scene(config)}
            if config.get("cleanup"):
                report["cleanupAppliedObjects"] = cleanup_transforms()
                cleaned_path = config.get("cleanedPath")
                if cleaned_path:
                    os.makedirs(os.path.dirname(cleaned_path), exist_ok=True)
                    bpy.ops.wm.save_as_mainfile(filepath=cleaned_path, check_existing=False)
                    report["cleanedBlend"] = cleaned_path
            export = run_export(config)
            if export:
                report["export"] = export
        write_result(result_path, report)
    except Exception as exc:
        write_result(result_path, {"schemaVersion": 1, "mode": config.get("mode", "preflight"),
                                   "error": str(exc), "traceback": traceback.format_exc()[-8000:]})
        raise


if __name__ == "__main__":
    main()
