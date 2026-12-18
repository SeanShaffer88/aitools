#!/usr/bin/env python3
"""Check SvgForge PNG/PDF and core commands through a chosen CLI entry point."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image


SVG = """<svg xmlns="http://www.w3.org/2000/svg" width="17" height="19">
  <rect x="1" y="2" width="10" height="12" fill="#e02424"/>
  <text x="2" y="10" font-family="sans-serif" font-size="4">A</text>
</svg>
"""


def run(command, cwd, args, *, expect_ok=True):
    result = subprocess.run(
        [*command, *args], cwd=cwd, capture_output=True, text=True, timeout=30
    )
    if (result.returncode == 0) != expect_ok:
        raise RuntimeError(f"{args[0]} returned {result.returncode}: {result.stderr.strip()}")
    return result


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def smoke(command):
    with tempfile.TemporaryDirectory(prefix="svgforge export proof ") as root:
        cwd = Path(root)
        src = cwd / "source diagram.svg"
        src.write_text(SVG, encoding="utf-8")
        original = src.read_bytes()
        run(command, cwd, ["export", src.name, "transparent sample.png", "--format", "png"])
        run(command, cwd, ["--quiet", "export", src.name, "sample page.pdf", "--format", "pdf"])
        with Image.open(cwd / "transparent sample.png") as raw:
            require(raw.format == "PNG", "The output is not a PNG.")
            im = raw.convert("RGBA")
        require(im.size == (17, 19), "Unexpected PNG dimensions.")
        require(im.getpixel((0, 0))[3] == 0, "The outer pixel is not transparent.")
        require(im.getpixel((9, 12)) == (224, 36, 36, 255), "The fill pixel changed.")
        pdf = (cwd / "sample page.pdf").read_bytes()
        require(pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF"), "Invalid PDF envelope.")
        renderer = shutil.which("pdftoppm")
        if not renderer:
            raise RuntimeError("PDF rendering proof requires pdftoppm from Poppler.")
        run([renderer], cwd, ["-png", "-r", "96", "-singlefile", "sample page.pdf", "rendered"])
        with Image.open(cwd / "rendered.png") as raw:
            rendered = raw.convert("RGB")
        require(rendered.size == (17, 19), "Unexpected rasterized PDF page size.")
        require(rendered.getpixel((0, 0)) == (255, 255, 255), "Unexpected PDF background.")
        require(rendered.getpixel((9, 12)) == (224, 36, 36), "The rendered PDF fill pixel changed.")
        run(command, cwd, ["export", src.name, src.name, "--format", "png"], expect_ok=False)
        require(src.read_bytes() == original, "The source SVG changed.")
        run(command, cwd, ["new", "fresh.svg", "--width", "22", "--height", "23"])
        canvas = ET.parse(cwd / "fresh.svg").getroot()
        require(canvas.get("width") == "22" and canvas.get("height") == "23", "Core SVG generation failed.")
        return {"png": "17x19, RGBA pixels matched", "pdf": "17x19 at 96 dpi; raster pixels matched", "source": "unchanged", "core_svg": "22x23 canvas generated"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER, help="CLI prefix; use -- first")
    options = parser.parse_args()
    command = options.command[1:] if options.command[:1] == ["--"] else options.command
    if not command:
        parser.error("Provide a SvgForge command prefix.")
    print(json.dumps(smoke(command), indent=2))


if __name__ == "__main__":
    main()
