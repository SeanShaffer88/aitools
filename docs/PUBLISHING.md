# Publishing: Steam & itch.io

## Steam (steamcmd)

```powershell
.\tools\publishing\steam-upload.ps1 -AppId 480 -DepotId 481 -ContentDir "C:\src\mygame\build\steam" -User my_steam_user
```

Generates an appbuild VDF, then runs:

```
steamcmd +login <user> +run_appbuild <vdf> +quit
```

- Get `steamcmd` via winget (`Valve.SteamCMD`) — an installer-managed binary,
  so it is an external-only item (see `docs/RESOURCES.md`).
- Depot/content layout is configured in Steamworks partner backend; the VDF
  generated here uses `tools/publishing/` defaults — pass `-DepotId`/`-AppId`
  to match.
- CI uploads need a Steam Guard token or anonymous build account — keep
  credentials in CI secrets, never in the repo (see `docs/SECURITY.md`).

## itch.io (butler)

```bash
bash tools/publishing/itch-upload.sh --dir build/itchio/windows --channel windows --user you --game yourgame
# requires: butler on PATH (winget: itch.butler / brew install butler)
```

## Pre-publish checklist

1. `docs/RELEASING.md` steps 1–5 done (version bump, assets, validate, export).
2. Build artifacts staged per platform/channel.
3. Upload with `-WhatIf` / `--dry-run` first to verify paths.
4. Tag the release in git and push the tag.
