import argparse
import json
import sys
from pathlib import Path

import bpy


PARTS = {
    "Base": ((0, 0, 0.1), (2, 1, 0.2)),
    "Marker": ((0.55, 0.2, 0.4), (0.25, 0.2, 0.4)),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("create", "verify"))
    parser.add_argument("file", type=Path)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    args = parser.parse_args(argv)
    output = args.file.absolute()
    if output.suffix.lower() != ".glb":
        parser.error("Use a .glb file")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args.mode == "create":
        for name, (center, size) in PARTS.items():
            bpy.ops.mesh.primitive_cube_add(size=1, location=center)
            obj = bpy.context.object
            obj.name = name
            obj.dimensions = size
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        # Reserve a new file so an existing asset is never overwritten.
        with output.open("xb"):
            pass
        if bpy.ops.export_scene.gltf(filepath=str(output), export_format="GLB") != {"FINISHED"}:
            raise RuntimeError("Export did not finish")
    else:
        if bpy.ops.import_scene.gltf(filepath=str(output)) != {"FINISHED"}:
            raise RuntimeError("Import did not finish")
        objects = {obj.name: obj for obj in bpy.context.scene.objects}
        if set(objects) != PARTS.keys():
            raise ValueError(f"Unexpected objects: {sorted(objects)}")
        for name, (center, size) in PARTS.items():
            obj = objects[name]
            if obj.type != "MESH":
                raise ValueError(f"{name}: expected mesh")
            actual = (*obj.matrix_world.translation, *obj.dimensions)
            if any(not abs(a - b) < 0.0001 for a, b in zip(actual, (*center, *size))):
                raise ValueError(f"{name}: wrong center or size: {actual}")
    print(json.dumps({"mode": args.mode, "parts": sorted(PARTS), "status": "passed"}))


if __name__ == "__main__":
    main()
