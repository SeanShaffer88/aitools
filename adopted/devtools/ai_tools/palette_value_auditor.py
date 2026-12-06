"""Audit pixel-art images against a declared palette and value range."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import math

from .art_common import (MAX_FILES, emit_result, image_files, new_output_directory,
                         read_palette, relative_posix, sha256_file, write_json)
from .pixel_image import Image, PaletteIndex, blit, color_distance_sq, load_image, luminance, save_png

MAX_OUTPUT_PIXELS = 16_000_000


def _diff_sheet(before: Image, after: Image) -> Image:
    width, height = before.width * 3, before.height
    if width * height > MAX_OUTPUT_PIXELS:
        raise ValueError("side-by-side diff sheet would exceed 16 million pixels")
    result = Image(width, height, bytearray(width * height * 4))
    blit(result, before, 0, 0)
    blit(result, after, before.width, 0)
    third_x = before.width * 2
    for i in range(0, len(before.pixels), 4):
        delta = max(abs(before.pixels[i + c] - after.pixels[i + c]) for c in range(3))
        p = third_x * 4 + i
        result.pixels[p:p + 4] = bytes((delta, 0, delta, 255))
    return result


def audit_image(image: Image, palette: list[tuple[int, int, int]], index: PaletteIndex,
                min_luminance: int | None, max_luminance: int | None,
                min_value_span: int | None, include_transparent: bool,
                snap: bool) -> tuple[dict, Image | None]:
    allowed = set(palette)
    off_count = 0
    out_of_range = 0
    visible = 0
    low, high = 255, 0
    samples: Counter = Counter()
    sample_overflow = False
    mapped = bytearray(image.pixels) if snap else None
    nearest_cache: dict[tuple[int, int, int], tuple[int, int, int]] = {}
    for offset in range(0, len(image.pixels), 4):
        r, g, b, a = image.pixels[offset:offset + 4]
        if a == 0 and not include_transparent:
            continue
        visible += 1
        value = luminance(r, g, b)
        low, high = min(low, value), max(high, value)
        if (min_luminance is not None and value < min_luminance) or (max_luminance is not None and value > max_luminance):
            out_of_range += 1
        color = (r, g, b)
        if color not in allowed:
            off_count += 1
            if color in samples or len(samples) < 20_000:
                samples[color] += 1
            else:
                sample_overflow = True
        if mapped is not None:
            target = color
            nearest = nearest_cache.get(target)
            if nearest is None:
                nearest = index.nearest(target)
                if len(nearest_cache) < 65_536:
                    nearest_cache[target] = nearest
            mapped[offset:offset + 3] = bytes(nearest)
    value_span = high - low if visible else 0
    changed = Image(image.width, image.height, mapped) if mapped is not None else None
    examples = []
    for color, count in samples.most_common(24):
        nearest = index.nearest(color)
        distance = math.sqrt(color_distance_sq(color, nearest))
        examples.append({"color": "#%02X%02X%02X" % color, "pixels": count,
                         "nearestPaletteColor": "#%02X%02X%02X" % nearest,
                         "rgbDistance": round(distance, 3)})
    return ({"width": image.width, "height": image.height, "visiblePixels": visible,
             "offPalettePixels": off_count, "outOfRangeLuminancePixels": out_of_range,
             "luminanceRange": [low, high] if visible else None, "luminanceSpan": value_span,
             "offPaletteExamples": examples, "offPaletteExamplesTruncated": sample_overflow}, changed)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path, help="folder containing PNG/BMP sprites, atlases, or UI textures")
    parser.add_argument("--palette", required=True, type=Path, help="schemaVersion 1 JSON palette")
    parser.add_argument("--min-luminance", type=int, help="flag visible pixels below this 0..255 luma")
    parser.add_argument("--max-luminance", type=int, help="flag visible pixels above this 0..255 luma")
    parser.add_argument("--min-value-span", type=int, help="flag an image whose visible luma span is smaller")
    parser.add_argument("--near-duplicate-distance", type=int, default=8,
                        help="warn about palette entries this close in RGB space (0 disables; default 8)")
    parser.add_argument("--include-transparent", action="store_true", help="include fully transparent RGB in color checks")
    parser.add_argument("--snap", action="store_true", help="write palette-snapped copies (nearest RGB, no dithering)")
    parser.add_argument("--diff", action="store_true", help="write original/snapped/absolute-difference triptych PNGs")
    parser.add_argument("--output-dir", type=Path, help="new output directory, required for --snap/--diff")
    parser.add_argument("--max-files", type=int, default=MAX_FILES)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = Path(args.assets).resolve(strict=True)
        if args.assets.is_symlink() or not root.is_dir():
            raise ValueError("assets must be a non-symlink directory")
        if not 1 <= args.max_files <= 20_000:
            raise ValueError("--max-files must be from 1 to 20000")
        for name, value in (("--min-luminance", args.min_luminance), ("--max-luminance", args.max_luminance),
                            ("--min-value-span", args.min_value_span)):
            if value is not None and not 0 <= value <= 255:
                raise ValueError(f"{name} must be from 0 to 255")
        if args.min_luminance is not None and args.max_luminance is not None and args.min_luminance > args.max_luminance:
            raise ValueError("--min-luminance must not exceed --max-luminance")
        if not 0 <= args.near_duplicate_distance <= 100:
            raise ValueError("--near-duplicate-distance must be from 0 to 100")
        if (args.snap or args.diff) and not args.output_dir:
            raise ValueError("--output-dir is required with --snap or --diff")
        palette_data = read_palette(args.palette)
        palette = palette_data["parsedColors"]
        lower = args.min_luminance if args.min_luminance is not None else palette_data.get("minLuminance")
        upper = args.max_luminance if args.max_luminance is not None else palette_data.get("maxLuminance")
        span_limit = args.min_value_span if args.min_value_span is not None else palette_data.get("minValueSpan")
        index = PaletteIndex(palette)
        files = image_files(root, args.max_files)
        if not files:
            raise ValueError("no PNG/BMP images found")
        findings = []
        duplicate_pairs = []
        threshold_sq = args.near_duplicate_distance ** 2
        if args.near_duplicate_distance:
            for i, first in enumerate(palette):
                for second in palette[i + 1:]:
                    d2 = color_distance_sq(first, second)
                    if d2 <= threshold_sq:
                        duplicate_pairs.append({"first": "#%02X%02X%02X" % first,
                                                "second": "#%02X%02X%02X" % second,
                                                "rgbDistance": round(math.sqrt(d2), 3)})
            if duplicate_pairs:
                findings.append({"code": "NearDuplicatePaletteColors", "path": str(args.palette),
                                 "severity": "warning", "message": "palette entries are close in RGB space",
                                 "pairs": duplicate_pairs})
        records = []
        def process(stage=None):
            for path in files:
                rel = relative_posix(path, root)
                try:
                    image = load_image(path)
                    report, snapped = audit_image(image, palette, index, lower, upper, span_limit,
                                                  args.include_transparent, args.snap or args.diff)
                    record = {"path": rel, **report, "sha256": sha256_file(path)}
                    if report["offPalettePixels"]:
                        findings.append({"code": "OffPalettePixels", "path": rel, "severity": "error",
                                         "message": "visible pixels are not exact members of the target palette",
                                         "pixelCount": report["offPalettePixels"],
                                         "examples": report["offPaletteExamples"]})
                    if report["outOfRangeLuminancePixels"]:
                        findings.append({"code": "LuminanceThreshold", "path": rel, "severity": "error",
                                         "message": "visible pixels fall outside the configured luma range",
                                         "pixelCount": report["outOfRangeLuminancePixels"],
                                         "minimum": lower, "maximum": upper})
                    if span_limit is not None and report["visiblePixels"] and report["luminanceSpan"] < span_limit:
                        findings.append({"code": "MuddyValueContrast", "path": rel, "severity": "error",
                                         "message": "visible luminance span is below the configured minimum",
                                         "actualSpan": report["luminanceSpan"], "minimumSpan": span_limit})
                    if stage is not None and snapped is not None:
                        if args.snap:
                            snap_path = stage / "snapped" / (rel + ".snapped.png")
                            save_png(snap_path, snapped)
                            record["snapped"] = str(snap_path.relative_to(stage).as_posix())
                        if args.diff:
                            diff_path = stage / "diffs" / (rel + ".diff.png")
                            save_png(diff_path, _diff_sheet(image, snapped))
                            record["diff"] = str(diff_path.relative_to(stage).as_posix())
                    records.append(record)
                except Exception as exc:
                    findings.append({"code": "ImageReadOrProcessError", "path": rel, "severity": "error",
                                     "message": str(exc)})
        if args.output_dir:
            with new_output_directory(args.output_dir, [root]) as stage:
                process(stage)
                report = {"schemaVersion": 1, "tool": "PaletteValueAuditor", "palette": palette_data.get("name", args.palette.name),
                          "paletteColors": ["#%02X%02X%02X" % c for c in palette],
                          "thresholds": {"minLuminance": lower, "maxLuminance": upper, "minValueSpan": span_limit,
                                         "nearDuplicateDistance": args.near_duplicate_distance},
                          "imageCount": len(records), "images": records, "findings": findings}
                write_json(stage / "scan-report.json", report)
        else:
            process()
        if not records and not findings:
            findings.append({"code": "NoImages", "path": str(root), "severity": "error", "message": "no images inspected"})
        return emit_result("PaletteValueAuditor", findings, args.text, imageCount=len(records),
                           palette=palette_data.get("name", args.palette.name), images=records,
                           thresholds={"minLuminance": lower, "maxLuminance": upper, "minValueSpan": span_limit,
                                       "nearDuplicateDistance": args.near_duplicate_distance},
                           outputDirectory=str(args.output_dir) if args.output_dir else None)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        return emit_result("PaletteValueAuditor", [{"code": "SetupError", "path": "", "severity": "error", "message": str(exc)}], args.text)


if __name__ == "__main__":
    raise SystemExit(main())
