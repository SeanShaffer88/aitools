# Verify the four Toolbox utility commands

Use this on Windows 11 x64 after staging the four core 1.0.1 wheels in an isolated Python environment. The same Python environment must contain Pillow and SoundFile. Keep CairoSVG out of the core-only environment.

```powershell
& $candidatePython -I harnesses/testing/toolbox_utility_smoke.py `
  --launcher $stagedToolboxLauncher --pwsh (Get-Command pwsh).Source
```

Use absolute paths to the intended Python and Toolbox launcher. The test uses generated inputs in a disposable directory: an image, a blank SVG, a WAV tone, and a Markdown template with JSON data. It compares direct output to Toolbox output, checks dimensions or values, and verifies that input bytes did not change. It expects the optional SVG export to report that Cairo is unavailable and leave no output. It invokes the commands through the real launcher, which uses its usual local audit log.

This harness does not install packages, change launcher files, verify downloaded dependencies, or prove all formats. It covers only the named fixtures and the selected launcher/runtime. Do not run it with a launcher that has not been reviewed.

## Development routes

Use `harnesses/testing/toolbox_dev_routes_smoke.py` with the staged or active launcher, the approved PowerShell executable, and an absolute path to the approved Git executable:

```powershell
& $candidatePython -I harnesses/testing/toolbox_dev_routes_smoke.py `
  --launcher $stagedToolboxLauncher --pwsh $approvedPowerShell --git $approvedGit
```

This creates a disposable Git repo and reads its status. It then creates an Android project-shaped fixture, checks that DroidForge detects the locally configured ADB, and calls a stub Gradle wrapper. The DroidForge diagnostic can contact the local ADB server, but this harness does not print device identifiers, install an app, or run a real Android build. Run it only where the intended ADB is available. No existing project is used.

## OCR route

Use the OCR smoke check with Pillow and an existing local TrueType font:

```powershell
& $candidatePython -I harnesses/testing/toolbox_ocr_route_smoke.py `
  --launcher $stagedToolboxLauncher --pwsh $approvedPowerShell --font $approvedFont
```

The harness generates two scans of known English text, uses the pinned local Tesseract route to read them, then checks that duplicate output names and existing files are refused. It compares input hashes. It does not use existing documents, install Tesseract, or check other languages or scan quality.

## OcrBatch 1.0.1 release

[Version 1.0.1](https://github.com/SeanShaffer88/OcrBatch/releases/tag/v1.0.1) publishes the overwrite protection and batch-name check. The tag matches the tested source tree. [Tagged Windows and Linux tests](https://github.com/SeanShaffer88/OcrBatch/actions/runs/50323586791) and the [release build](https://github.com/SeanShaffer88/OcrBatch/actions/runs/50323586857) passed. The exact release wheel passed real English OCR on Windows with generated scans. The active Toolbox route passed the same single-scan, batch and overwrite checks. Public assets matched the staged hashes. The test did not cover other OCR languages.

## SvgForge PNG and PDF route

Run this export check with Python 3.10+, Pillow, Poppler's pdftoppm on PATH, and a configured SvgForge export runtime:

    python harnesses/testing/svgforge_export_smoke.py -- svgforge
    python harnesses/testing/svgforge_export_smoke.py -- pwsh -NoProfile -File <Toolbox.ps1> svgforge

The script creates synthetic files in a temporary folder. It checks dimensions, a solid color and a transparent pixel in the PNG. It checks the PDF file structure and renders the page with Poppler at 96 DPI to check dimensions and colors. It also checks source overwrite protection and basic SVG creation. It does not validate every pixel, every font, PDF/A, accessibility, or untrusted SVG input.

On Windows 11 x64, the active Toolbox launcher passed these checks with SvgForge 1.0.1, CairoSVG 2.9.1 and Cairo 1.18.6. The local renderer is scoped to the SvgForge command. Toolbox verified 37 tool pins and 24 child pins. The OcrBatch English OCR route and source-preservation checks passed after the change.

## DockLite route

On Windows with the local Docker Desktop Linux engine running, pass absolute paths:

    python harnesses/testing/toolbox_docklite_read_only_smoke.py --launcher <Toolbox.ps1> --pwsh <pwsh.exe> --docker <docker.exe>

The fixture compares status and inventory using read-only commands, does not print inventory, and checks that the Toolbox launcher refuses unsupported commands before dispatch. It creates no containers or images and does not exercise logs, builds, or container lifecycle operations. Results can differ if another process changes the inventory during the test.

## ModelShed route

On Windows, with Ollama already running locally, pass absolute paths:

    python harnesses/testing/toolbox_modelshed_read_only_smoke.py --launcher <Toolbox.ps1> --pwsh <pwsh.exe>

The check compares version, inventory names and IDs against the loopback Ollama service, without printing model names. It verifies that the model inventory did not change and that the Toolbox launcher rejects commands other than info and list. It does not download, load, run, import, or delete models. A user change to the inventory during the check can cause a mismatch.
