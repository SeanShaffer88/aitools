# Verify the four Toolbox utility commands

Use this on Windows 11 x64 after staging the four core 1.0.1 wheels in an isolated Python environment. The same Python environment must contain Pillow and SoundFile. Keep CairoSVG out of the core-only environment.

```powershell
& $candidatePython -I harnesses/testing/toolbox_utility_smoke.py `
  --launcher $stagedToolboxLauncher --pwsh (Get-Command pwsh).Source
```

Use absolute paths to the intended Python and Toolbox launcher. The test uses generated inputs in a disposable directory: an image, a blank SVG, a WAV tone, and a Markdown template with JSON data. It compares direct output to Toolbox output, checks dimensions or values, and verifies that input bytes did not change. It expects the optional SVG export to report that Cairo is unavailable and leave no output. It invokes the commands through the real launcher, which uses its usual local audit log.

This harness does not install packages, change launcher files, verify downloaded dependencies, or prove all formats. It covers only the named fixtures and the selected launcher/runtime. Do not run it with a launcher that has not been reviewed.
