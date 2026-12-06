# ScenePrefabSweeper

Statically trace resource references in a Godot, Unity, or Blender project; report broken links and likely unused textures/audio/scripts. It never deletes files. Quarantine is a reviewed, opt-in copy-and-verify move.

```powershell
# Godot or Unity auto-detection
py -3 -m ai_tools scene-prefab-sweeper C:\Projects\Game

# Blender external links; requires an explicit local Blender executable
py -3 -m ai_tools scene-prefab-sweeper C:\Projects\ModelLibrary `
  --engine blender --blender 'C:\Tools\blender.exe'

# First produce a plan, review JSON, then repeat with --apply
py -3 -m ai_tools scene-prefab-sweeper C:\Projects\Game `
  --engine godot --quarantine D:\Quarantine\Game-Review
py -3 -m ai_tools scene-prefab-sweeper C:\Projects\Game `
  --engine godot --quarantine D:\Quarantine\Game-Review --apply `
  --select 'art/old-icon.png' --select 'audio/unused.ogg'

# Only after reviewing all candidates, move the full detected set explicitly
py -3 -m ai_tools scene-prefab-sweeper C:\Projects\Game `
  --engine godot --quarantine D:\Quarantine\Game-Review --apply --all-detected
```

Godot mode traces literal `res://` paths in text scenes/resources/scripts/config/import metadata. `uid://` references are counted but not resolved because the tool does not have Godot's editor UID/import cache. Unity mode maps `.meta` GUIDs referenced from text assets and skips likely string-loaded `Resources`/`StreamingAssets` candidates. Blender mode invokes the checked-in reference script (1 GiB per-file cap) with `--disable-autoexec` to inspect linked libraries, images, sounds, and movie clips; opening untrusted `.blend` data is still not a sandbox. All modes are bounded to `--max-files` and text-size limits.

An orphan is only a **static-analysis candidate**. Runtime-built paths, plugin conventions, class registration, reflection, resources loaded by name, conditional scene paths, Unity Addressables, and editor tooling can make an apparently unused file live. Review the full report before moving anything. `--quarantine` without `--apply` is plan-only and creates no directory. `--apply` requires one or more `--select` paths or the explicit `--all-detected` switch; applied moves require a new directory outside the project. Files are copied to their relative path, size/SHA-256 verified, sources are rechecked, then source files are unlinked. A retained `quarantine-manifest.json` records the move. Quarantine is capped at 512 MiB per file and 2 GiB total. If an error occurs before verification, source files remain; partial quarantine copies may need manual review. Broken-link findings do not imply the engine would fail in every runtime configuration.

Exit `0` has no error-severity findings (orphan warnings may remain), `2` includes broken links/setup errors (argparse syntax errors also exit `2`).
