# AtlasBleedChecker

Inspect a regular grid in a PNG/BMP atlas for geometry and declared gutters, then optionally replicate each tile's edge pixels into an extruded layout. Writes JSON rectangles/anchors that can be adapted to Godot or Unity import settings.

```powershell
py -3 -m ai_tools atlas-bleed-checker .\Art\terrain.png `
  --tile-width 16 --tile-height 16 --spacing-x 0 --spacing-y 0 `
  --required-gutter 2 --extrude 2 --output-dir .\Art\terrain-clean
```

Grid dimensions are inferred from the image, tile size, margins, and spacing unless `--columns` is given. `--required-gutter` is an explicit project policy; the tool does not assume that every target requires the same gutter. Opaque or non-black RGB pixels in declared spacing are reported as heuristic bleed risks. `--extrude N` makes a new PNG with N replicated border pixels around every tile and writes `atlas-metadata.json` with source rect, packed rect, content rect, and center anchor.

Inputs are PNG or uncompressed 24/32-bit BMP. No source pixels are changed. Output directories must be new; an output directory is optional for read-only inspection and required for extrusion. Atlas output is limited to 8192 pixels per side and 16 million pixels. It does not infer collision shapes, autotile rules, or guarantee results for a particular mipmap/filter/compression configuration. Exit `0` means no error-severity finding (heuristic warnings may remain), `2` indicates a violated required gutter or setup/image error (argparse syntax errors also exit `2`).
