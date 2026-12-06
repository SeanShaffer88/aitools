# Other engines: Unreal & Unity

This repo is Godot-first, but the same agent workflow applies to Unreal Engine 5
and Unity. The `tools/unreal/` and `tools/unity/` scripts wrap their standard
CLI entry points.

## Unreal Engine 5 (Windows-centric)

Prereqs: UE 5.x installed (default root `C:\Program Files\Epic Games\UE_5.5`),
Visual Studio with C++ workload, project `.uproject`.

```powershell
# Generate VS project files after cloning/branch changes
.\tools\unreal\unreal-generate-project.ps1 -Project "C:\src\MyGame\MyGame.uproject"

# Cook + package a Win64 Development build
.\tools\unreal\unreal-build.ps1 -Project "C:\src\MyGame\MyGame.uproject" -Platform Win64 -Configuration Development -Cook -Stage -Package -ArchiveDir "C:\src\MyGame\build\package"

# Clean generated dirs
.\tools\unreal\unreal-clean.ps1 -ProjectDir "C:\src\MyGame"
```

CI: see `tools/ci/workflows/unreal-ci.yml`. Android from Unreal uses the same
NDK/SDK setup as Godot — `tools/android-ndk/*` applies unchanged.

## Unity (2022.3 LTS / 6 recommended)

Prereqs: Unity Hub + an editor install. `tools/unity/unity-find-install.ps1`
lists detected editors.

```powershell
# Add templates/unity/EditorBuild.example.cs to Assets/Editor/, then:
.\tools\unity\unity-build.ps1 -ProjectPath "C:\src\MyUnityGame" -BuildTarget Android -LogFile build.log
```

```bash
bash tools/unity/unity-build.sh --project /src/MyUnityGame --build-target Android
```

CI: see `tools/ci/workflows/unity-ci.yml` (uses `game-ci/unity-builder`).

## Cross-engine notes

- **Android NDK/CMake, adb, keystore, symbolizing** — engine-agnostic; reuse
  `tools/android-ndk/*` for both.
- **Asset pipeline** — engine-agnostic; reuse `tools/asset-pipeline/*`.
- **Localization / save games** — engine-agnostic JSON tooling in
  `tools/localization/` and `tools/save-game/`.
- **Export presets** — Godot presets live in `templates/godot/`; Unreal uses
  `templates/unreal/build-cook-run.example.txt`; Unity uses
  `templates/unity/EditorBuild.example.cs`.
