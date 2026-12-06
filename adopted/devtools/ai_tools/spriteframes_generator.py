"""Render Blender/GLB models from fixed angles and build a Godot SpriteFrames resource."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil

from .art_common import emit_result, new_output_directory, write_json
from .blender_bridge import resolve_blender, run_blender_script
from .pixel_image import Image, blit, load_image, save_png

MAX_SHEET_PIXELS = 16_000_000
MAX_SHEET_SIDE = 8192


def animation_slug(name: str, clip_index: int, direction_degrees: float) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", name.strip()).strip("-_").lower() or "animation"
    return f"{slug[:40]}_{clip_index:02d}_angle_{int(round(direction_degrees)) % 360:03d}"


def validate_resource_path(value: str) -> str:
    if not value.startswith("res://") or any(ch in value for ch in '\"\'\r\n'):
        raise ValueError("--resource-path must be a safe Godot res:// path")
    parts = value[6:].replace("\\", "/").split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("--resource-path must not contain empty, dot, or parent segments")
    return value


def build_tres(animations: list[dict], texture_path: str, loop: bool) -> str:
    resource_path = validate_resource_path(texture_path)
    subresources = []
    animation_values = []
    subresource_id = 0
    for animation in animations:
        frame_values = []
        for rect in animation["rects"]:
            identity = f"AtlasTexture_{subresource_id:04d}"
            subresource_id += 1
            subresources.append("[sub_resource type=\"AtlasTexture\" id=\"" + identity + "\"]\n"
                                "atlas = ExtResource(\"1_sheet\")\n"
                                f"region = Rect2({rect['x']}, {rect['y']}, {rect['width']}, {rect['height']})\n")
            frame_values.append({"duration": 1.0, "texture": identity})
        frame_text = ", ".join("{\"duration\": 1.0, \"texture\": SubResource(\"" + frame["texture"] + "\")}" for frame in frame_values)
        animation_values.append("{\"frames\": [" + frame_text + "], "
                                f"\"loop\": {'true' if loop else 'false'}, "
                                f"\"name\": &\"{animation['name']}\", \"speed\": {animation['fps']}}}")
    header = f"[gd_resource type=\"SpriteFrames\" load_steps={subresource_id + 2} format=3]\n\n"
    ext = f"[ext_resource type=\"Texture2D\" path=\"{resource_path}\" id=\"1_sheet\"]\n\n"
    resource = "[resource]\nanimations = [" + ",\n".join(animation_values) + "]\n"
    return header + ext + "\n".join(subresources) + resource


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path, help=".blend or .glb model file")
    parser.add_argument("--blender", required=True, help="explicit local Blender executable path")
    parser.add_argument("--output-dir", required=True, type=Path, help="new output directory for sheet, atlas metadata, and .tres")
    parser.add_argument("--preset", choices=("isometric", "top-down", "side"), default="isometric")
    parser.add_argument("--directions", type=int, choices=(4, 8, 16), default=8)
    parser.add_argument("--frame-size", type=int, default=128, help="square orthographic render size, 16..512")
    parser.add_argument("--action", action="append", default=[], help="Blender action name to render; repeatable; default is all actions")
    parser.add_argument("--start-frame", type=int)
    parser.add_argument("--end-frame", type=int)
    parser.add_argument("--frame-step", type=int, default=1)
    parser.add_argument("--fps", type=float, default=12.0)
    parser.add_argument("--resource-path", default="res://spritesheet.png", help="Godot Texture2D path used by the generated .tres")
    parser.add_argument("--no-loop", action="store_true", help="mark generated Godot animations as non-looping")
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        source = args.model.resolve(strict=True)
        if args.model.is_symlink() or not source.is_file() or source.suffix.lower() not in {".blend", ".glb", ".gltf"}:
            raise ValueError("model must be a regular .blend, .glb, or .gltf file")
        blender = resolve_blender(args.blender)
        if not 16 <= args.frame_size <= 512:
            raise ValueError("--frame-size must be from 16 to 512")
        if (args.start_frame is None) != (args.end_frame is None):
            raise ValueError("--start-frame and --end-frame must be supplied together")
        if args.start_frame is not None and (args.end_frame < args.start_frame or args.end_frame - args.start_frame > 10_000):
            raise ValueError("animation frame range is invalid or too large")
        if not 1 <= args.frame_step <= 20 or not math.isfinite(args.fps) or not 0.01 <= args.fps <= 240:
            raise ValueError("frame step or FPS is outside supported bounds")
        if not 1 <= args.timeout <= 1800 or len(args.action) > 32 or len(set(args.action)) != len(args.action):
            raise ValueError("timeout/action list is outside supported bounds")
        resource_path = validate_resource_path(args.resource_path)
        findings = []
        with new_output_directory(args.output_dir) as stage:
            render_dir = stage / "_rendered"
            config = {"sourcePath": str(source), "renderDir": str(render_dir), "frameSize": args.frame_size,
                      "directions": args.directions, "preset": args.preset, "actions": args.action,
                      "startFrame": args.start_frame, "endFrame": args.end_frame,
                      "frameStep": args.frame_step}
            report = run_blender_script(blender, source, "render_sprites.py", config, args.timeout)
            if report.get("error"):
                raise ValueError("Blender render failed: " + report["error"])
            raw_frames = report.get("frames")
            clips = report.get("clips")
            if not isinstance(raw_frames, list) or not raw_frames or not isinstance(clips, list) or not clips:
                raise ValueError("Blender returned no frame or clip metadata")
            if len(raw_frames) > 2000:
                raise ValueError("Blender frame count exceeds the 2000-frame limit")
            groups = {}
            source_images = {}
            for item in raw_frames:
                if not isinstance(item, dict):
                    raise ValueError("invalid Blender frame record")
                filename = item.get("file")
                if not isinstance(filename, str) or Path(filename).name != filename:
                    raise ValueError("Blender frame path is not a simple filename")
                image_path = render_dir / filename
                image = load_image(image_path)
                if image.width != args.frame_size or image.height != args.frame_size:
                    raise ValueError("Blender frame has inconsistent dimensions")
                source_images[filename] = image
                key = (int(item["clipIndex"]), int(item["directionIndex"]))
                groups.setdefault(key, []).append(item)
            for values in groups.values():
                values.sort(key=lambda record: int(record["frame"]))
            clip_count = len(clips)
            expected_rows = clip_count * args.directions
            if set(groups) != {(clip, direction) for clip in range(clip_count) for direction in range(args.directions)}:
                raise ValueError("Blender returned an incomplete clip/direction grid")
            columns = max(len(values) for values in groups.values())
            sheet_width, sheet_height = columns * args.frame_size, expected_rows * args.frame_size
            if sheet_width > MAX_SHEET_SIDE or sheet_height > MAX_SHEET_SIDE or sheet_width * sheet_height > MAX_SHEET_PIXELS:
                raise ValueError("sprite sheet exceeds 8192px/side or 16 million pixel limits")
            sheet = Image(sheet_width, sheet_height, bytearray(sheet_width * sheet_height * 4))
            animations = []
            atlas_frames = []
            for clip_index, clip in enumerate(clips):
                clip_name = str(clip.get("name", f"clip-{clip_index}"))
                for direction in range(args.directions):
                    key = (clip_index, direction)
                    frame_records = groups[key]
                    degrees = float(frame_records[0].get("directionDegrees", 360.0 * direction / args.directions))
                    animation_name = animation_slug(clip_name, clip_index, degrees)
                    rects = []
                    for column, frame in enumerate(frame_records):
                        x, y = column * args.frame_size, (clip_index * args.directions + direction) * args.frame_size
                        blit(sheet, source_images[frame["file"]], x, y)
                        rect = {"x": x, "y": y, "width": args.frame_size, "height": args.frame_size}
                        rects.append(rect)
                        atlas_frames.append({"animation": animation_name, "clip": clip_name,
                            "directionIndex": direction, "directionDegrees": degrees,
                            "frame": int(frame["frame"]), "rect": rect,
                            "anchor": [args.frame_size / 2.0, args.frame_size / 2.0]})
                    animations.append({"name": animation_name, "clip": clip_name,
                        "directionIndex": direction, "directionDegrees": degrees,
                        "fps": args.fps, "rects": rects})
            save_png(stage / "spritesheet.png", sheet)
            tres = build_tres(animations, resource_path, not args.no_loop)
            with (stage / "animations.tres").open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(tres)
            atlas = {"schemaVersion": 1, "sheet": "spritesheet.png", "width": sheet_width,
                     "height": sheet_height, "frameSize": args.frame_size, "columns": columns,
                     "rows": expected_rows, "anchor": [args.frame_size / 2.0, args.frame_size / 2.0],
                     "animations": animations, "frames": atlas_frames}
            write_json(stage / "atlas.json", atlas)
            manifest = {"schemaVersion": 1, "tool": "SpriteFramesGenerator", "source": source.name,
                "preset": args.preset, "directions": args.directions, "frameSize": args.frame_size,
                "fps": args.fps, "loop": not args.no_loop, "resourcePath": resource_path,
                "frameCount": len(raw_frames), "animationCount": len(animations),
                "artifacts": ["spritesheet.png", "atlas.json", "animations.tres"],
                "limitations": ["Requires an explicitly selected local Blender executable; rendering is headless and uses the checked-in script with auto-execution disabled.",
                                "A fixed orthographic camera and center anchor keep cell bounds stable; animation outside the static model bounds can still clip.",
                                "Generated .tres uses Godot SpriteFrames/AtlasTexture text resources; open/import it in the target Godot project to validate its version-specific parser."]}
            write_json(stage / "spriteframes-manifest.json", manifest)
            shutil.rmtree(render_dir)
        return emit_result("SpriteFramesGenerator", findings, args.text, outputDirectory=str(args.output_dir),
                           frameCount=len(raw_frames), animationCount=len(animations),
                           resourcePath=resource_path, artifacts=["spritesheet.png", "atlas.json", "animations.tres"],
                           limitations=manifest["limitations"])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return emit_result("SpriteFramesGenerator", [{"code": "SetupOrRenderError", "path": str(args.model),
            "severity": "error", "message": str(exc)}], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
