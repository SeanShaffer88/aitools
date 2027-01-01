# Workflow recipes

Use `docs/AI-INDEX.md` to route other tasks. Read each tool's help before use;
dry-run writes and check exit codes.

## Bootstrap

Windows setup scripts: `tools/download-common-tools.ps1` and `tools/android-ndk/`;
read `docs/PREREQUISITES.md` before installing SDKs.

## Godot + Android

Start from `templates/godot/starter-2d-game/` or `starter-3d-mobile/`.
Use a project-local Android export preset, then validate/export with tools in
`tools/godot/`. Native plugin examples are in
`templates/godot/android-plugin-kotlin/` and `templates/android-kotlin-cpp/`.
Android ABI targets such as `arm64-v8a` are not Windows targets.

## Asset preparation

`tools/asset-pipeline/` contains batch image processing, spritesheets, audio
normalization, video conversion, metadata stripping, and asset checks. Read the
selected tool's help before any in-place operation.

For one trusted local binary glTF asset on Windows, the optional [GLB wrapper](../tools/asset-pipeline/glb-validator/README.md) checks container validity and Khronos validator results using exact, separately provisioned dependencies. It does not install or replace them, and does not replace native importer or game tests.

## Web API stack

Copy `templates/web/express-ts-api/` or `fastapi-python/`; use its Dockerfile,
or copy `templates/web/docker/` for the Compose stack. The stack targets
`linux/amd64`; use a local `.env` based on `.env.example` and never commit real
credentials.

## Repository validation

Run `bash tools/ci/run-all-checks.sh`; Windows PowerShell equivalent is
`pwsh -NoProfile -File tools/ci/run-all-checks.ps1`. GitHub Actions CI is in
`.github/workflows/ci.yml`. Release workflow templates are in `templates/ci/`.
