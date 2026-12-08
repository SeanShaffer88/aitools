# Publishing and release artifacts

## Release preparation

Use `docs/RELEASING.md` for Godot/Android build steps and the project-specific
release workflow. `tools/publishing/gen-changelog.(ps1|sh)` creates a changelog
from Git history. `tools/publishing/verify-release-bundle.(ps1|sh)` verifies ZIP
SHA-256 sidecars and rejects likely secret files inside archives.

```bash
bash tools/publishing/gen-changelog.sh --since v1.0.0
bash tools/publishing/verify-release-bundle.sh --dir ./dist
```

## Upload integrations

- `tools/publishing/steam-upload.ps1` wraps steamcmd; keep credentials outside the repo.
- `tools/publishing/itch-upload.sh` wraps butler; keep credentials outside the repo.
- Required external binaries and setup are documented in `docs/RESOURCES.md`.

Always inspect the target path and run dry-run/WhatIf when the tool supports it.
Never place account credentials or signing material in source, logs, or release
archives. Use `docs/SECURITY.md` for the secrets policy.
