"""Check tile atlas gutters and optionally extrude edge pixels into a clean atlas."""
from __future__ import annotations

import argparse
from pathlib import Path

from .art_common import emit_result, new_output_directory, sha256_file, write_json
from .pixel_image import Image, load_image, save_png

MAX_ATLAS_PIXELS = 16_000_000
MAX_SIDE = 8192


def grid_size(image: Image, tile_w: int, tile_h: int, margin_x: int, margin_y: int,
              spacing_x: int, spacing_y: int, columns: int | None):
    usable_w = image.width - margin_x
    usable_h = image.height - margin_y
    stride_x, stride_y = tile_w + spacing_x, tile_h + spacing_y
    if usable_w < tile_w or usable_h < tile_h:
        raise ValueError("tile size and margin do not fit inside the image")
    cols = columns if columns is not None else (usable_w + spacing_x) // stride_x
    rows = (usable_h + spacing_y) // stride_y
    if cols < 1 or rows < 1:
        raise ValueError("no complete tiles fit in the atlas")
    needed_w = margin_x + cols * tile_w + (cols - 1) * spacing_x
    needed_h = margin_y + rows * tile_h + (rows - 1) * spacing_y
    if needed_w > image.width or needed_h > image.height:
        raise ValueError("declared columns, tile dimensions, and spacing exceed the atlas bounds")
    return cols, rows, image.width - needed_w, image.height - needed_h


def inspect_gutters(image: Image, tile_w: int, tile_h: int, margin_x: int, margin_y: int,
                    spacing_x: int, spacing_y: int, cols: int, rows: int):
    opaque = 0
    colored = 0
    checked = 0
    # Count each gutter pixel once. Outer margins are deliberately not classified as inter-tile gutters.
    for row in range(rows):
        for col in range(cols - 1):
            x0 = margin_x + col * (tile_w + spacing_x) + tile_w
            for y in range(margin_y + row * (tile_h + spacing_y), margin_y + row * (tile_h + spacing_y) + tile_h):
                for x in range(x0, x0 + spacing_x):
                    i = (y * image.width + x) * 4
                    r, g, b, a = image.pixels[i:i + 4]
                    checked += 1
                    opaque += a > 0
                    colored += (r | g | b) != 0
    for row in range(rows - 1):
        y0 = margin_y + row * (tile_h + spacing_y) + tile_h
        for col in range(cols):
            x0 = margin_x + col * (tile_w + spacing_x)
            for y in range(y0, y0 + spacing_y):
                for x in range(x0, x0 + tile_w):
                    i = (y * image.width + x) * 4
                    r, g, b, a = image.pixels[i:i + 4]
                    checked += 1
                    opaque += a > 0
                    colored += (r | g | b) != 0
    return {"gutterPixelsChecked": checked, "opaqueGutterPixels": opaque,
            "nonBlackGutterPixels": colored}


def extrude_atlas(image: Image, tile_w: int, tile_h: int, margin_x: int, margin_y: int,
                  spacing_x: int, spacing_y: int, cols: int, rows: int, amount: int) -> tuple[Image, list[dict]]:
    cell_w, cell_h = tile_w + amount * 2, tile_h + amount * 2
    out_w, out_h = cols * cell_w, rows * cell_h
    if out_w > MAX_SIDE or out_h > MAX_SIDE or out_w * out_h > MAX_ATLAS_PIXELS:
        raise ValueError("extruded atlas would exceed 8192px/side or 16 million pixels")
    output = Image(out_w, out_h, bytearray(out_w * out_h * 4))
    metadata = []
    for row in range(rows):
        for col in range(cols):
            source_x = margin_x + col * (tile_w + spacing_x)
            source_y = margin_y + row * (tile_h + spacing_y)
            dest_x, dest_y = col * cell_w, row * cell_h
            for y in range(-amount, tile_h + amount):
                src_y = source_y + min(max(y, 0), tile_h - 1)
                dst_y = dest_y + y + amount
                for x in range(-amount, tile_w + amount):
                    src_x = source_x + min(max(x, 0), tile_w - 1)
                    dst_x = dest_x + x + amount
                    src = (src_y * image.width + src_x) * 4
                    dst = (dst_y * output.width + dst_x) * 4
                    output.pixels[dst:dst + 4] = image.pixels[src:src + 4]
            metadata.append({"id": f"tile_{row:03d}_{col:03d}", "row": row, "column": col,
                             "sourceRect": {"x": source_x, "y": source_y, "width": tile_w, "height": tile_h},
                             "packedRect": {"x": dest_x, "y": dest_y, "width": cell_w, "height": cell_h},
                             "contentRect": {"x": dest_x + amount, "y": dest_y + amount,
                                             "width": tile_w, "height": tile_h},
                             "anchor": [tile_w / 2, tile_h / 2], "extrusion": amount})
    return output, metadata


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("atlas", type=Path, help="PNG or uncompressed 24/32-bit BMP atlas")
    parser.add_argument("--tile-width", type=int, required=True)
    parser.add_argument("--tile-height", type=int, required=True)
    parser.add_argument("--columns", type=int, help="infer from image width when omitted")
    parser.add_argument("--margin-x", type=int, default=0)
    parser.add_argument("--margin-y", type=int, default=0)
    parser.add_argument("--spacing-x", type=int, default=0)
    parser.add_argument("--spacing-y", type=int, default=0)
    parser.add_argument("--required-gutter", type=int, default=0,
                        help="minimum declared inter-tile spacing; 0 makes no engine-specific assumption")
    parser.add_argument("--extrude", type=int, default=0, help="replicate tile edges by this many pixels")
    parser.add_argument("--output-dir", type=Path, help="new output directory for atlas metadata and optional extruded PNG")
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        for value, name, lower, upper in ((args.tile_width, "tile-width", 1, 8192),
                                          (args.tile_height, "tile-height", 1, 8192),
                                          (args.margin_x, "margin-x", 0, 8192),
                                          (args.margin_y, "margin-y", 0, 8192),
                                          (args.spacing_x, "spacing-x", 0, 8192),
                                          (args.spacing_y, "spacing-y", 0, 8192),
                                          (args.required_gutter, "required-gutter", 0, 8192),
                                          (args.extrude, "extrude", 0, 256)):
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError(f"--{name} must be from {lower} to {upper}")
        if args.columns is not None and not 1 <= args.columns <= 8192:
            raise ValueError("--columns must be from 1 to 8192")
        if args.extrude and not args.output_dir:
            raise ValueError("--output-dir is required when --extrude is nonzero")
        source = args.atlas.resolve(strict=True)
        if args.atlas.is_symlink() or not source.is_file():
            raise ValueError("atlas must be a regular non-symlink file")
        image = load_image(source)
        cols, rows, remainder_x, remainder_y = grid_size(image, args.tile_width, args.tile_height,
            args.margin_x, args.margin_y, args.spacing_x, args.spacing_y, args.columns)
        gutter = inspect_gutters(image, args.tile_width, args.tile_height, args.margin_x, args.margin_y,
                                 args.spacing_x, args.spacing_y, cols, rows)
        findings = []
        if (cols > 1 and args.spacing_x == 0) or (rows > 1 and args.spacing_y == 0):
            findings.append({"code": "NoSourceGutter", "path": source.name, "severity": "warning",
                             "message": "adjacent tile cells have no declared inter-tile gutter; edge extrusion can reduce filtering bleed"})
        if args.required_gutter and ((cols > 1 and args.spacing_x < args.required_gutter) or
                                     (rows > 1 and args.spacing_y < args.required_gutter)):
            findings.append({"code": "InsufficientGutter", "path": source.name, "severity": "error",
                             "message": "declared atlas spacing is below the requested minimum",
                             "required": args.required_gutter, "spacingX": args.spacing_x, "spacingY": args.spacing_y})
        if gutter["opaqueGutterPixels"]:
            findings.append({"code": "OpaqueGutterPixels", "path": source.name, "severity": "warning",
                             "message": "declared inter-tile gutter contains visible pixels; inspect for bleed or intentional spacing art",
                             "pixelCount": gutter["opaqueGutterPixels"]})
        if gutter["nonBlackGutterPixels"] > gutter["opaqueGutterPixels"]:
            findings.append({"code": "TransparentGutterRGB", "path": source.name, "severity": "warning",
                             "message": "transparent gutter pixels carry non-black RGB values that may bleed under filtering",
                             "pixelCount": gutter["nonBlackGutterPixels"] - gutter["opaqueGutterPixels"]})
        tiles = []
        for row in range(rows):
            for col in range(cols):
                x, y = args.margin_x + col * (args.tile_width + args.spacing_x), args.margin_y + row * (args.tile_height + args.spacing_y)
                tiles.append({"id": f"tile_{row:03d}_{col:03d}", "row": row, "column": col,
                              "rect": {"x": x, "y": y, "width": args.tile_width, "height": args.tile_height},
                              "anchor": [args.tile_width / 2, args.tile_height / 2]})
        metadata = {"schemaVersion": 1, "tool": "AtlasBleedChecker", "source": source.name,
                    "sourceSha256": sha256_file(source), "sourceSize": {"width": image.width, "height": image.height},
                    "tileSize": {"width": args.tile_width, "height": args.tile_height},
                    "grid": {"columns": cols, "rows": rows, "marginX": args.margin_x, "marginY": args.margin_y,
                             "spacingX": args.spacing_x, "spacingY": args.spacing_y,
                             "unusedRightPixels": remainder_x, "unusedBottomPixels": remainder_y},
                    "gutterInspection": gutter, "tiles": tiles,
                    "limitations": ["This is a geometric/pixel heuristic; it cannot predict every engine filtering, mipmap, compression, or import-setting artifact.",
                                    "Tile and collision/autotile semantics are not inferred from pixels."]}
        if args.output_dir:
            with new_output_directory(args.output_dir) as stage:
                if args.extrude:
                    out_image, extruded_tiles = extrude_atlas(image, args.tile_width, args.tile_height,
                        args.margin_x, args.margin_y, args.spacing_x, args.spacing_y, cols, rows, args.extrude)
                    save_png(stage / "extruded-atlas.png", out_image)
                    metadata["extrudedAtlas"] = {"path": "extruded-atlas.png", "extrude": args.extrude,
                        "width": out_image.width, "height": out_image.height, "tiles": extruded_tiles}
                write_json(stage / "atlas-metadata.json", metadata)
        return emit_result("AtlasBleedChecker", findings, args.text, atlas=str(source),
                           grid={"columns": cols, "rows": rows}, gutterInspection=gutter,
                           extrusion=args.extrude, outputDirectory=str(args.output_dir) if args.output_dir else None,
                           limitations=metadata["limitations"])
    except (OSError, ValueError, TypeError) as exc:
        return emit_result("AtlasBleedChecker", [{"code": "SetupError", "path": str(args.atlas),
            "severity": "error", "message": str(exc)}], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
