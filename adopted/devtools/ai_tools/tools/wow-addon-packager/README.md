# WowAddonPackager

Build a local WoW addon ZIP from a validated `.toc` load graph. The default is a read-only plan; `--apply` writes one new archive after the report is reviewed.

```powershell
$Addon = 'C:\Projects\ExampleAddon'
$Output = Join-Path $env:TEMP 'ExampleAddon-review.zip'
py -3 -m ai_tools wow-addon-packager "$Addon" --interface 110200 --include 'art/icon.tga' --output "$Output" --json
# Review files[] and warnings, then explicitly create the new ZIP:
py -3 -m ai_tools wow-addon-packager "$Addon" --interface 110200 --include 'art/icon.tga' --output "$Output" --apply --json
```

## Selection and safety

- The packager runs the existing `toc-manifest-linter` in-process and blocks packaging on TOC/XML audit errors. Pass the target interface explicitly. `--toc` selects a root-level TOC when the addon has more than one.
- The ZIP contains the selected `.toc`, its statically listed files and recursively referenced XML `<Script>`/`<Include>` files, plus only the exact repeatable `--include RELATIVE_FILE` paths supplied. Use `--include` for textures, sounds, or other assets referenced dynamically. Globs, absolute paths, traversal, symlinks, case-colliding paths, and non-regular files are refused.
- The archive root folder name defaults to the selected TOC basename. `--addon-name` may state that name explicitly but must match the TOC basename.
- `--output` must be a new `.zip` file outside the addon source tree, and its parent directory must already exist. Existing archives are never overwritten. The archive is built from reviewed files; their sizes and SHA-256 hashes are checked before and during writing. Inputs that change during packaging abort the operation and any partial archive created by this invocation is removed.
- The tool is offline and never executes Lua, downloads `.pkgmeta` externals, installs files into `Interface/AddOns`, or uploads/releases the ZIP. It does not infer dynamic Lua paths, runtime dependencies, or live-client compatibility. Package the approved dependency files explicitly or use the separately reviewed external packager workflow.
- Bounded to 5,000 files, 128 MiB per file, and 512 MiB total source bytes.

JSON is the default; `--text` prints a short summary. The JSON report includes the shared `status`, `summary`, `issues[]` envelope, selected file hashes, audit evidence, and whether an archive was written.

Exit codes: `0` = plan/package complete (warnings may be reported); `1` = invalid input, source/output I/O, or refused overwrite; `2` = TOC/XML audit errors. A plan is not a distribution-ready or in-client certification.
