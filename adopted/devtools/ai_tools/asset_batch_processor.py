"""Normalize sprite-sheet cell grids and losslessly compress local textures."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess

from .art_common import (MAX_FILES, emit_result, image_files, new_output_directory,
                         sha256_file, write_json)
from .pixel_image import Image, encode_png, load_image

MAX_OUTPUT_SIDE = 8192
MAX_OUTPUT_PIXELS = 16_000_000


def normalize_sheet(image: Image, frame_width: int, frame_height: int, gutter: int) -> tuple[Image, dict]:
    columns = (image.width + frame_width - 1) // frame_width
    rows = (image.height + frame_height - 1) // frame_height
    width = columns * frame_width + max(0, columns - 1) * gutter
    height = rows * frame_height + max(0, rows - 1) * gutter
    if width > MAX_OUTPUT_SIDE or height > MAX_OUTPUT_SIDE or width * height > MAX_OUTPUT_PIXELS:
        raise ValueError("normalized sheet exceeds 8192px per side or 16 million pixels")
    output = Image(width, height, bytearray(width * height * 4))
    for row in range(rows):
        for column in range(columns):
            source_x, source_y = column * frame_width, row * frame_height
            copy_width = min(frame_width, image.width - source_x)
            copy_height = min(frame_height, image.height - source_y)
            target_x = column * (frame_width + gutter)
            target_y = row * (frame_height + gutter)
            for dy in range(copy_height):
                src = ((source_y + dy) * image.width + source_x) * 4
                dst = ((target_y + dy) * output.width + target_x) * 4
                output.pixels[dst:dst + copy_width * 4] = image.pixels[src:src + copy_width * 4]
    return output, {"columns": columns, "rows": rows, "frameWidth": frame_width,
                    "frameHeight": frame_height, "gutter": gutter,
                    "paddedRight": columns * frame_width - image.width,
                    "paddedBottom": rows * frame_height - image.height}


def run_oxipng(executable: Path, path: Path, level: int) -> None:
    command = [str(executable), "-o", str(level), "--preserve", str(path)]
    try:
        completed = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, timeout=300, shell=False,
                                   env={"PATH": os.defpath, **({"SYSTEMROOT": os.environ["SYSTEMROOT"]}
                                                                if os.name == "nt" and "SYSTEMROOT" in os.environ else {})})
    except subprocess.TimeoutExpired as exc:
        raise ValueError("oxipng timed out after 300 seconds") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-1000:]
        raise ValueError(f"oxipng exited {completed.returncode}: {detail}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path, help="directory containing PNG/BMP sprite sheets")
    parser.add_argument("--output-dir", required=True, type=Path, help="new output directory; inputs remain untouched")
    parser.add_argument("--frame-width", type=int, required=True)
    parser.add_argument("--frame-height", type=int, required=True)
    parser.add_argument("--gutter", type=int, default=0, help="transparent pixels inserted between cells")
    parser.add_argument("--zlib-level", type=int, default=9, help="built-in PNG compression level (0..9)")
    parser.add_argument("--oxipng", type=Path, help="optional explicit local oxipng executable; never searched/downloaded")
    parser.add_argument("--max-files", type=int, default=MAX_FILES)
    parser.add_argument("--text", action="store_true")
    args = parser.parse_args(argv)
    try:
        root = args.assets.resolve(strict=True)
        if args.assets.is_symlink() or not root.is_dir():
            raise ValueError("assets must be a non-symlink directory")
        if not 1 <= args.frame_width <= 2048 or not 1 <= args.frame_height <= 2048:
            raise ValueError("frame dimensions must be from 1 to 2048")
        if not 0 <= args.gutter <= 64 or not 0 <= args.zlib_level <= 9:
            raise ValueError("gutter must be 0..64 and zlib level 0..9")
        if not 1 <= args.max_files <= MAX_FILES:
            raise ValueError(f"--max-files must be from 1 to {MAX_FILES}")
        oxipng = None
        if args.oxipng:
            if args.oxipng.is_symlink() or not args.oxipng.is_file():
                raise ValueError("--oxipng must be an explicit regular local executable file")
            oxipng = args.oxipng.resolve(strict=True)
        files = image_files(root, args.max_files)
        if not files:
            raise ValueError("no PNG/BMP sprite sheets found")
        records, findings = [], []
        with new_output_directory(args.output_dir, [root]) as stage:
            for source in files:
                rel = source.relative_to(root).as_posix()
                try:
                    original = load_image(source)
                    normalized, grid = normalize_sheet(original, args.frame_width, args.frame_height, args.gutter)
                    target = stage / "textures" / (rel + ".normalized.png")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(encode_png(normalized, args.zlib_level))
                    size_before_external = target.stat().st_size
                    if oxipng:
                        run_oxipng(oxipng, target, min(args.zlib_level, 6))
                    # Reject a malformed or truncated optimizer result before publishing the output tree.
                    verified = load_image(target)
                    if verified.width != normalized.width or verified.height != normalized.height or verified.pixels != normalized.pixels:
                        raise ValueError("compressed output does not match normalized source pixels")
                    records.append({"source": rel, "sourceSha256": sha256_file(source),
                                    "output": target.relative_to(stage).as_posix(),
                                    "outputSha256": sha256_file(target), "sourceSizeBytes": source.stat().st_size,
                                    "outputSizeBytes": target.stat().st_size,
                                    "builtinCompressedSizeBytes": size_before_external,
                                    "sourceDimensions": {"width": original.width, "height": original.height},
                                    "outputDimensions": {"width": normalized.width, "height": normalized.height},
                                    "grid": grid, "compressor": "oxipng" if oxipng else "python-zlib"})
                except Exception as exc:
                    findings.append({"code": "AssetProcessError", "path": rel, "severity": "error",
                                     "message": str(exc)})
            manifest = {"schemaVersion": 1, "tool": "GameAssetBatchProcessor", "telemetry": False,
                        "networkAccess": "NotPerformed", "frameGrid": {"width": args.frame_width,
                        "height": args.frame_height, "gutter": args.gutter}, "zlibLevel": args.zlib_level,
                        "compressor": "oxipng" if oxipng else "python-zlib", "assets": records,
                        "limitations": ["Grid normalization pads incomplete right/bottom cells with transparent pixels; it does not infer animation names or resize artwork.",
                                        "The built-in path re-encodes lossless PNG; BMP inputs become PNG. Explicit oxipng runs only against staged output files.",
                                        "No network, telemetry, package installation, or remote service is used by this helper."]}
            write_json(stage / "asset-batch-manifest.json", manifest)
        if not records and not findings:
            findings.append({"code": "NoAssets", "path": str(root), "severity": "error", "message": "no texture files processed"})
        return emit_result("GameAssetBatchProcessor", findings, args.text, assetCount=len(records),
                           outputDirectory=str(args.output_dir), telemetry=False,
                           networkAccess="NotPerformed", manifest="asset-batch-manifest.json")
    except (OSError, ValueError, TypeError) as exc:
        return emit_result("GameAssetBatchProcessor", [{"code": "SetupError", "path": str(args.assets),
                          "severity": "error", "message": str(exc)}], args.text,
                          telemetry=False, networkAccess="NotPerformed")


if __name__ == "__main__":
    raise SystemExit(main())
