# AssetBatchProcessor

Normalize local sprite-sheet grids and losslessly re-encode PNG textures. The tool uses Python's standard library and the repository's bounded PNG/BMP reader; it never installs or downloads an optimizer, calls a remote service, or sends telemetry.

```powershell
python -m ai_tools asset-batch-processor C:\Game\Art\Sheets `
  --output-dir C:\Game\_generated\Sheets `
  --frame-width 64 --frame-height 64 --gutter 2 --zlib-level 9
```

- `assets` is scanned recursively for `.png` and uncompressed supported `.bmp` files. Symlinks are skipped. `--max-files` defaults to 5,000.
- `--frame-width` and `--frame-height` are required (1–2048). Incomplete cells at the right and bottom are padded with transparent pixels. `--gutter` (0–64) adds transparent pixels between cells; existing artwork is copied unchanged.
- The built-in encoder writes PNG with zlib level 0–9. BMP inputs become PNG. Output names end in `.normalized.png` under `textures/`.
- Optional `--oxipng C:\Tools\oxipng.exe` invokes only that explicit local executable on staged output files. It is never searched for or downloaded. Pixels are decoded and compared after compression.
- `--output-dir` must be a new directory outside the input tree; inputs are never overwritten. Failed jobs do not publish a partial output directory.
- `asset-batch-manifest.json` records dimensions, grid/padding, compressor, input/output SHA-256 hashes and sizes. The JSON result reports per-file processing errors; exit `2` means at least one file failed.

Images are bounded to 8,192 pixels per side and 16 million output pixels. This is grid normalization, not automatic frame detection, resizing, animation naming, lossy compression, or an atlas importer. Review the generated cell grid before changing Godot import settings.
