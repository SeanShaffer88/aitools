# Releasing a Godot or Android build

This checklist covers a project's build release. The repo's own tags and GitHub
releases are separate; see `docs/PUBLISHING.md` and `templates/ci/` for those.

## 1. Version and assets

Update the project's version and changelog. Run relevant checks from
`tools/asset-pipeline/` before export; use `-WhatIf` for in-place changes when
available.

## 2. Validate and export Godot

Use the exact project-specific preset names and output paths:

```bash
bash tools/godot/validate-project.sh --project .
bash tools/godot/export-all-presets.sh --project . --out build/exports
```

## 3. Android signing and device checks

Keep release keystores and passwords local/untracked or in CI secrets. Build an
APK/AAB using the project's Android preset, then test on a real Android device.
Android ABI names such as `arm64-v8a` do not imply Windows ARM64 support.

## 4. CI and release bundle

Run `bash tools/ci/run-all-checks.sh` for this repo. Use the target project's
workflow to build its artifacts; release workflow templates are in `templates/ci/`.
Verify ZIP checksum sidecars and scan archives with
`tools/publishing/verify-release-bundle.sh --dir <dist-dir>`.

See `docs/SECURITY.md` before handling signing credentials.
