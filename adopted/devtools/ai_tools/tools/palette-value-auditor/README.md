# PaletteValueAuditor

Check a folder of sprite art against a small RGB palette, optional value thresholds, and near-duplicate palette colors. It can write snapped PNG copies and a three-panel original/snapped/difference sheet.

```powershell
py -3 -m ai_tools palette-value-auditor .\Art\Sprites `
  --palette .\winter-palette.json --min-luminance 18 --max-luminance 238 `
  --min-value-span 72 --snap --diff --output-dir .\ArtAudit
```

Palette file (schema version 1; see also [`schemas/art-palette.example.json`](../../../schemas/art-palette.example.json)):

```json
{
  "schemaVersion": 1,
  "name": "winter-16",
  "colors": ["#101820", "#284B63", "#5FA8D3", "#E7F2F8"],
  "minLuminance": 16,
  "maxLuminance": 240,
  "minValueSpan": 64
}
```

Command-line thresholds override palette thresholds. Luminance is an 8-bit Rec. 709 luma proxy, not a linear-light measurement. Fully transparent pixels are ignored unless `--include-transparent` is set. Palette matching uses exact RGB membership; snapping maps to nearest RGB color with no dithering and preserves alpha. `--near-duplicate-distance` (default 8, RGB Euclidean distance) warns when two palette entries are very close; use 0 to disable.

Inputs are PNG or uncompressed 24/32-bit BMP; PNG interlace is unsupported. Decoded images are limited to 8 million pixels and 64 MiB compressed input. `--output-dir` must be new and outside the scanned folder. It contains `snapped/`, `diffs/`, and `scan-report.json` as requested. Each diff image places the original, snapped result, and a magenta absolute-difference view side by side. If neither `--snap` nor `--diff` is used, the command is read-only and no output directory is required.

JSON v1 reports off-palette pixel counts, nearest-color examples, luminance violations, value span, and palette duplicate warnings. Exit `0` means no error-severity findings (warnings may remain), `2` means an audit/setup finding (argparse syntax errors also exit `2`). A clean audit does not certify artistic intent or engine import settings.
