# RenderStylizer

Apply repeatable pixel-grid downsampling, channel posterization, a deterministic four-neighbor edge pass, and optional strict palette snapping to a directory of rendered frames.

```powershell
py -3 -m ai_tools render-stylizer .\RawRenders `
  --output-dir .\Stylized --pixel-size 4 --levels 12 `
  --edge-threshold 28 --edge-color '#101018' --palette .\winter-palette.json
```

`--pixel-size N` samples one center pixel from each N×N source block and shrinks output dimensions by N (rounded up). It is nearest-sample downscaling, not antialiased resizing. `--levels` quantizes each RGB channel to 2..256 levels. `--edge-threshold` inks pixels whose local luma difference reaches the threshold or border transparent pixels; `--edge-color` defaults to `#101018`. A `schemaVersion: 1` JSON palette uses the same `colors` schema as PaletteValueAuditor. Palette snap runs last and uses nearest RGB without dithering. Alpha is preserved.

Input PNG/BMP files are processed recursively; the new output directory must be outside the input tree. The manifest records input/output hashes and exact settings. There is no random dither or per-frame palette training, which avoids adding stochastic flicker, but source camera/light/pose variation can still shimmer. Processing is deterministic for a given image and settings; it is not a temporal coherence solver. Exit `0` completes, `2` reports setup/frame errors (argparse syntax errors also exit `2`).
