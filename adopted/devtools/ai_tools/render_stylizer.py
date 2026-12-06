"""Deterministic pixel-downscale, color-quantization, and edge pass for rendered art."""
from __future__ import annotations

import argparse
from pathlib import Path

from .art_common import (MAX_FILES, emit_result, image_files, new_output_directory,
                         read_palette, relative_posix, sha256_file, write_json)
from .art_common import parse_color
from .pixel_image import Image, PaletteIndex, luminance, load_image, save_png


def pixel_downscale(image: Image, block: int) -> Image:
    if block == 1:
        return Image(image.width, image.height, bytearray(image.pixels))
    width = (image.width + block - 1) // block
    height = (image.height + block - 1) // block
    output = Image(width, height, bytearray(width * height * 4))
    for y in range(height):
        source_y = min(image.height - 1, y * block + block // 2)
        for x in range(width):
            source_x = min(image.width - 1, x * block + block // 2)
            src = (source_y * image.width + source_x) * 4
            dst = (y * width + x) * 4
            output.pixels[dst:dst + 4] = image.pixels[src:src + 4]
    return output


def posterize(image: Image, levels: int) -> None:
    if levels >= 256:
        return
    scale = levels - 1
    for i in range(0, len(image.pixels), 4):
        for channel in range(3):
            value = image.pixels[i + channel]
            image.pixels[i + channel] = round(round(value * scale / 255) * 255 / scale)


def edge_posterize(image: Image, threshold: int, edge_color: tuple[int, int, int]) -> None:
    original = bytearray(image.pixels)
    width, height = image.width, image.height
    for y in range(height):
        for x in range(width):
            offset = (y * width + x) * 4
            if original[offset + 3] == 0:
                continue
            current = luminance(*original[offset:offset + 3])
            edge = False
            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if nx < 0 or ny < 0 or nx >= width or ny >= height:
                    continue
                neighbor = (ny * width + nx) * 4
                if original[neighbor + 3] == 0 or abs(current - luminance(*original[neighbor:neighbor + 3])) >= threshold:
                    edge = True
                    break
            if edge:
                image.pixels[offset:offset + 3] = bytes(edge_color)


def lock_palette(image: Image, index: PaletteIndex) -> None:
    cache = {}
    for offset in range(0, len(image.pixels), 4):
        if image.pixels[offset + 3] == 0:
            continue
        color = tuple(image.pixels[offset:offset + 3])
        mapped = cache.get(color)
        if mapped is None:
            mapped = index.nearest(color)
            if len(cache) < 65_536:
                cache[color] = mapped
        image.pixels[offset:offset + 3] = bytes(mapped)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("renders", type=Path, help="folder of rendered PNG/BMP frames")
    parser.add_argument("--output-dir", required=True, type=Path, help="new output directory for deterministic PNG copies")
    parser.add_argument("--pixel-size", type=int, default=1,
                        help="nearest-sample block size; output dimensions shrink by this factor")
    parser.add_argument("--levels", type=int, help="posterize each RGB channel to this many levels (2..256)")
    parser.add_argument("--palette", type=Path, help="optional strict RGB palette JSON; nearest-color, no dithering")
    parser.add_argument("--edge-threshold", type=int, help="posterize local four-neighbor luma/alpha edges (1..255)")
    parser.add_argument("--edge-color", default="#101018", help="outline color as #RRGGBB (default #101018)")
    parser.add_argument("--max-files", type=int, default=MAX_FILES)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = Path(args.renders).resolve(strict=True)
        if args.renders.is_symlink() or not root.is_dir():
            raise ValueError("renders must be a non-symlink directory")
        if not 1 <= args.pixel_size <= 128:
            raise ValueError("--pixel-size must be from 1 to 128")
        if args.levels is not None and not 2 <= args.levels <= 256:
            raise ValueError("--levels must be from 2 to 256")
        if args.edge_threshold is not None and not 1 <= args.edge_threshold <= 255:
            raise ValueError("--edge-threshold must be from 1 to 255")
        if not 1 <= args.max_files <= 20_000:
            raise ValueError("--max-files must be from 1 to 20000")
        edge_color = parse_color(args.edge_color)
        palette_data = read_palette(args.palette) if args.palette else None
        palette_index = PaletteIndex(palette_data["parsedColors"]) if palette_data else None
        files = image_files(root, args.max_files)
        if not files:
            raise ValueError("no PNG/BMP render files found")
        records, findings = [], []
        with new_output_directory(args.output_dir, [root]) as stage:
            for path in files:
                rel = path.relative_to(root).as_posix()
                try:
                    image = load_image(path)
                    result = pixel_downscale(image, args.pixel_size)
                    if args.levels is not None:
                        posterize(result, args.levels)
                    if args.edge_threshold is not None:
                        edge_posterize(result, args.edge_threshold, edge_color)
                    if palette_index:
                        lock_palette(result, palette_index)
                    out_path = stage / "images" / (rel + ".stylized.png")
                    save_png(out_path, result)
                    records.append({"source": rel, "sourceSha256": sha256_file(path),
                                    "output": out_path.relative_to(stage).as_posix(),
                                    "outputSha256": sha256_file(out_path),
                                    "sourceSize": {"width": image.width, "height": image.height},
                                    "outputSize": {"width": result.width, "height": result.height}})
                except Exception as exc:
                    findings.append({"code": "ImageProcessError", "path": rel, "severity": "error", "message": str(exc)})
            manifest = {"schemaVersion": 1, "tool": "RenderStylizer", "settings": {
                "pixelSize": args.pixel_size, "levels": args.levels,
                "palette": palette_data.get("name", args.palette.name) if palette_data else None,
                "paletteColors": ["#%02X%02X%02X" % color for color in palette_data["parsedColors"]] if palette_data else None,
                "edgeThreshold": args.edge_threshold, "edgeColor": "#%02X%02X%02X" % edge_color,
                "dithering": "none", "gridOrigin": "top-left, shared pixel alignment per input image"},
                "images": records,
                "limitations": ["The same deterministic settings and palette avoid added random/dither shimmer, but cannot remove motion/lighting changes in source renders.",
                                "Pixel-size downscaling samples the center of each block; it is not an antialiased resizer."]}
            write_json(stage / "stylizer-manifest.json", manifest)
        if not records and not findings:
            findings.append({"code": "NoImages", "path": str(root), "severity": "error", "message": "no render images processed"})
        return emit_result("RenderStylizer", findings, args.text, imageCount=len(records), settings=manifest["settings"],
                           outputDirectory=str(args.output_dir), limitations=manifest["limitations"])
    except (OSError, ValueError, TypeError) as exc:
        return emit_result("RenderStylizer", [{"code": "SetupError", "path": str(args.renders), "severity": "error", "message": str(exc)}], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
