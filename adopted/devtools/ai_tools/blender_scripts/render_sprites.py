"""Render a model at fixed orthographic angles and frame size for SpriteFrames packing."""
import json
import math
import os
import re
import sys
import traceback

import bpy
from mathutils import Vector


def write_result(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=True, indent=2)


def safe_slug(value):
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", value.strip()).strip("-_")
    return slug[:48] or "animation"


def import_model(config):
    path = config.get("sourcePath", "")
    if path.lower().endswith(".glb") or path.lower().endswith(".gltf"):
        if not hasattr(bpy.ops.import_scene, "gltf"):
            raise RuntimeError("Blender glTF importer is unavailable")
        bpy.ops.import_scene.gltf(filepath=path)
    elif not path.lower().endswith(".blend"):
        raise RuntimeError("input must be .blend, .glb, or .gltf")


def world_bounds():
    corners = []
    for obj in bpy.context.scene.objects:
        if obj.type not in {"MESH", "CURVE", "FONT", "SURFACE"}:
            continue
        try:
            corners.extend(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)
        except Exception:
            continue
    if not corners:
        raise RuntimeError("scene has no renderable mesh/curve bounds")
    minimum = Vector((min(v.x for v in corners), min(v.y for v in corners), min(v.z for v in corners)))
    maximum = Vector((max(v.x for v in corners), max(v.y for v in corners), max(v.z for v in corners)))
    center = (minimum + maximum) * 0.5
    diagonal = (maximum - minimum).length
    return center, max(diagonal, 0.1)


def action_list(config):
    requested = config.get("actions") or []
    if requested:
        actions = []
        for name in requested:
            action = bpy.data.actions.get(name)
            if action is None:
                raise RuntimeError("requested action does not exist: " + name)
            actions.append(action)
        return actions
    actions = list(bpy.data.actions)
    return actions[:32]


def main():
    config_path = sys.argv[sys.argv.index("--") + 1]
    with open(config_path, "r", encoding="utf-8") as stream:
        config = json.load(stream)
    result_path = config["resultPath"]
    try:
        import_model(config)
        scene = bpy.context.scene
        frame_size = int(config["frameSize"])
        direction_count = int(config["directions"])
        preset = config["preset"]
        elevation = {"isometric": math.radians(35.264), "top-down": math.radians(89.5),
                     "side": 0.0}[preset]
        center, radius = world_bounds()
        camera_data = bpy.data.cameras.new("DevToolsSpriteCamera")
        camera = bpy.data.objects.new("DevToolsSpriteCamera", camera_data)
        scene.collection.objects.link(camera)
        camera_data.type = "ORTHO"
        camera_data.ortho_scale = radius * 1.55
        camera_data.lens = 50
        scene.camera = camera
        scene.render.resolution_x = frame_size
        scene.render.resolution_y = frame_size
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.image_settings.color_depth = "8"
        scene.render.film_transparent = True
        try:
            scene.view_settings.view_transform = "Standard"
        except Exception:
            pass
        render_dir = config["renderDir"]
        os.makedirs(render_dir, exist_ok=True)
        actions = action_list(config)
        clips = []
        if actions:
            for action in actions:
                start = int(config["startFrame"]) if config.get("startFrame") is not None else int(math.floor(action.frame_range[0]))
                end = int(config["endFrame"]) if config.get("endFrame") is not None else int(math.ceil(action.frame_range[1]))
                clips.append((action.name or "action", action, start, end))
        else:
            start = int(config["startFrame"]) if config.get("startFrame") is not None else int(scene.frame_start)
            end = int(config["endFrame"]) if config.get("endFrame") is not None else int(scene.frame_end)
            clips.append(("default", None, start, end))
        frame_step = int(config["frameStep"])
        total = sum(len(range(start, end + 1, frame_step)) * direction_count for _name, _action, start, end in clips)
        if total < 1 or total > 2000:
            raise RuntimeError("render request must produce 1..2000 frames")
        armature = next((obj for obj in scene.objects if obj.type == "ARMATURE"), None)
        frames = []
        for clip_index, (clip_name, action, start, end) in enumerate(clips):
            if end < start or end - start > 10000:
                raise RuntimeError("invalid animation frame range")
            if action is not None and armature is not None:
                armature.animation_data_create()
                armature.animation_data.action = action
            for direction in range(direction_count):
                angle = 2.0 * math.pi * direction / direction_count
                horizontal = math.cos(elevation)
                direction_vector = Vector((math.cos(angle) * horizontal,
                                           math.sin(angle) * horizontal,
                                           math.sin(elevation)))
                camera.location = center + direction_vector * radius * 2.5
                camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()
                for frame_number in range(start, end + 1, frame_step):
                    scene.frame_set(frame_number)
                    slug = safe_slug(clip_name)
                    filename = "clip-%02d-%s-dir-%02d-frame-%06d.png" % (clip_index, slug, direction, frame_number)
                    filepath = os.path.join(render_dir, filename)
                    scene.render.filepath = filepath
                    bpy.ops.render.render(write_still=True)
                    if not os.path.isfile(filepath):
                        raise RuntimeError("Blender did not create render " + filename)
                    frames.append({"file": filename, "clip": clip_name, "clipIndex": clip_index,
                                   "directionIndex": direction, "directionDegrees": round(360.0 * direction / direction_count, 3),
                                   "frame": frame_number, "anchor": [frame_size / 2.0, frame_size / 2.0]})
        write_result(result_path, {"schemaVersion": 1, "frameSize": frame_size, "directions": direction_count,
                                   "preset": preset, "frames": frames,
                                   "clips": [{"name": name, "start": start, "end": end} for name, _action, start, end in clips]})
    except Exception as exc:
        write_result(result_path, {"schemaVersion": 1, "error": str(exc), "traceback": traceback.format_exc()[-8000:]})
        raise


if __name__ == "__main__":
    main()
