# AI-native Developer Utilities

Thirty-six local CLI helpers for Godot, WoW addons, Rust/general project maintenance, userscripts, toolchain identity, and game-art pipelines. The suite uses Python 3.10+ and the standard library only; no package install, telemetry, or network service is built in. Optional Blender, ffmpeg, oxipng, and Godot integrations require an explicit local executable path and are never downloaded or auto-selected. The repository's existing PowerShell tools remain unchanged.

From the repository root on Windows 11 x64:

```powershell
py -3 -m ai_tools --help
py -3 -m ai_tools scene-diff .\old.tscn .\new.tscn --project C:\Projects\Game
```

The unified dispatcher emits compact JSON by default and accepts `--json` before or after a command; `--text` selects human-readable output where supported. Audit reports carry the shared `status`, string `summary`, and normalized `issues[]` envelope defined in [`../schemas/agent-tool-result-v1.schema.json`](../schemas/agent-tool-result-v1.schema.json), while retaining legacy tool-specific fields. Individual guides document exact arguments, exit codes, outputs, and limitations.

| Command | Guide | Purpose |
| --- | --- | --- |
| `scene-diff` | [SceneDiff](tools/scene-diff/README.md) | Compare Godot text scenes/resources and literal resource paths |
| `asset-health-guard` | [AssetHealthGuard](tools/asset-health-guard/README.md) | Find missing references, large assets, unreferenced audio, implicit collision settings |
| `signal-flow-spy` | [SignalFlowSpy](tools/signal-flow-spy/README.md) | Index static GDScript/C# signal declarations and uses |
| `godot-test-harness` | [GTHarness](tools/godot-test-harness/README.md) | Run an explicitly acknowledged headless Godot test script |
| `input-map-auditor` | [InputMapAuditor](tools/input-map-auditor/README.md) | Compare static script input actions with `project.godot` |
| `state-time-machine-validator` | [StateTimeMachineValidator](tools/state-time-machine-validator/README.md) | Validate JSON state graphs and save schema versions |
| `toc-manifest-linter` | [TocManifestLinter](tools/toc-manifest-linter/README.md) | Check WoW TOC metadata, target interface, and listed files |
| `wow-addon-packager` | [WowAddonPackager](tools/wow-addon-packager/README.md) | Plan or explicitly create a local ZIP from validated TOC/XML loads and explicitly included assets |
| `addon-memory-taint-auditor` | [AddonMemoryTaintAuditor](tools/addon-memory-taint-auditor/README.md) | Flag Lua patterns needing secure-execution review |
| `saved-variables-inspector` | [SavedVariablesInspector](tools/saved-variables-inspector/README.md) | Parse a safe SavedVariables table-literal subset without Lua execution |
| `addon-api-compat-checker` | [AddonApiCompatChecker](tools/addon-api-compat-checker/README.md) | Search against a small, advisory API compatibility catalog |
| `cargo-semantic-lint` | [CargoSemanticLint](tools/cargo-semantic-lint/README.md) | Run offline Cargo check/clippy and prioritize rustc diagnostics |
| `module-dep-graph` | [ModuleDepGraph](tools/module-dep-graph/README.md) | Approximate Rust module/import graph and cycle scan |
| `export-matrix` | [ExportMatrix](tools/export-matrix/README.md) | Validate declared export profiles without building/signing |
| `portable-env-auditor` | [PortableEnvAuditor](tools/portable-env-auditor/README.md) | Find source markers for network, telemetry, and broad writes |
| `release-manifest-gen` | [ReleaseManifestGen](tools/release-manifest-gen/README.md) | Generate SHA-256 manifest text and x64 release-name suggestions |
| `palette-value-auditor` | [PaletteValueAuditor](tools/palette-value-auditor/README.md) | Audit PNG/BMP pixel art against a declared palette and value thresholds; optionally snap and make triptych diffs |
| `blender-export-preflight` | [BlenderExportPreflight](tools/blender-export-preflight/README.md) | Headless .blend transform/topology/material/action/unit checks; optionally save a cleaned copy or export GLB/FBX |
| `audio-stem-polisher` | [AudioStemPolisher](tools/audio-stem-polisher/README.md) | Trim/fade/loop and RMS-normalize PCM WAV; explicitly selected ffmpeg adds OGG, other input formats, and EBU loudnorm |
| `atlas-bleed-checker` | [AtlasBleedChecker](tools/atlas-bleed-checker/README.md) | Inspect declared tile grids/gutters and optionally extrude edge pixels with JSON atlas metadata |
| `scene-prefab-sweeper` | [ScenePrefabSweeper](tools/scene-prefab-sweeper/README.md) | Find static Godot/Unity/Blender references, broken links, and potential orphans; hash-verify quarantine moves |
| `spriteframes-generator` | [SpriteFramesGenerator](tools/spriteframes-generator/README.md) | Render Blender/GLB models from fixed directions and pack PNG, atlas JSON, and a Godot SpriteFrames .tres |
| `render-stylizer` | [RenderStylizer](tools/render-stylizer/README.md) | Deterministically downscale, posterize edges, and/or snap rendered PNG/BMP frames to a fixed palette |
| `asset-batch-processor` | [AssetBatchProcessor](tools/asset-batch-processor/README.md) | Normalize sprite-sheet grids and losslessly compress local textures; optional explicit `oxipng` |
| `godot-uid-cache-auditor` | [GodotUidCacheAuditor](tools/godot-uid-cache-auditor/README.md) | Audit UID sidecars/import cache and list quarantine candidates without deleting or moving files |
| `autoload-signal-graph-validator` | [AutoloadSignalGraphValidator](tools/autoload-signal-graph-validator/README.md) | Statically check autoloads, scene-instanced paths, signal connections, and literal script paths |
| `headless-determinism-auditor` | [HeadlessDeterminismAuditor](tools/headless-determinism-auditor/README.md) | Run same-seed headless scene probes and compare compact snapshots with each other or a baseline |
| `shader-pipeline-budget-checker` | [ShaderPipelineBudgetChecker](tools/shader-pipeline-budget-checker/README.md) | Estimate static material/shader pipeline signatures for a chosen renderer |
| `node-leak-snapshotter` | [NodeLeakSnapshotter](tools/node-leak-snapshotter/README.md) | Probe scene teardown and report surviving scene nodes/orphans |
| `export-preset-integrity-linter` | [ExportPresetIntegrityLinter](tools/export-preset-integrity-linter/README.md) | Check preset filters, reachable resources, and selected Android/iOS settings |
| `build-artifact-size-reporter` | [BuildArtifactSizeReporter](tools/build-artifact-size-reporter/README.md) | Attribute exported directory/PCK bytes by resource type, scene, and folder; enforce budgets |
| `spriteframes-sync-validator` | [SpriteFramesSyncValidator](tools/spriteframes-sync-validator/README.md) | Validate SpriteFrames names/frame counts/FPS against contracts and scene consumers |
| `audio-bus-contract-checker` | [AudioBusContractChecker](tools/audio-bus-contract-checker/README.md) | Check bus routes against a manifest and locally measure LUFS/true-peak headroom contracts |
| `material-default-auditor` | [MaterialDefaultAuditor](tools/material-default-auditor/README.md) | Compare serialized material parameters with a map and optionally emit standalone override `.tres` files |
| `toolchain-lock` | [ToolchainLock](tools/toolchain-lock/README.md) | Capture or compare PATH order, resolved executable hashes, and PE architecture without running tools |
| `userscript-metadata-checker` | [UserscriptMetadataChecker](tools/userscript-metadata-checker/README.md) | Validate `.user.js` metadata and flag common privilege/DOM/CSP hazards |

## Output and safety

New agent-facing tools use exit `0` for pass, `1` for invalid/runtime/IO errors, and `2` for detected errors or drift. Existing commands retain their documented compatibility codes (most use `0`/`2`/`125`); check the linked command guide before branching on a legacy tool's result. Shared audit reports include `status`, `summary`, and normalized `issues[]` while preserving tool-specific fields. Results label the scanned scope; static checks are not proof of runtime behavior.

Read-only scanners do not modify their inputs. GTHarness, HeadlessDeterminismAuditor, and NodeLeakSnapshotter run Godot project code; Cargo writes build output; ReleaseManifestGen writes only when given `--output`. Godot runners require `--allow-project-code`; GTHarness also requires that flag. CargoSemanticLint requires `--allow-build-scripts`. These options acknowledge that Godot code, Cargo build scripts, and proc macros execute with the caller's permissions; they are not sandboxes. Cargo checks force Cargo offline mode. AssetBatchProcessor reads PNG/BMP spritesheets and writes only to a new output directory; its built-in path losslessly re-encodes PNG with Python zlib, while an optional explicitly selected local `oxipng` can further optimize staged output. It never downloads tools or accesses a network service. Existing image/audio generators also require a new output directory and never overwrite source assets. AudioStemPolisher's built-in path handles uncompressed PCM WAV with RMS dBFS normalization; it is not an EBU R128 meter. `--target-lufs`, non-WAV decoding, and OGG encoding require an explicitly supplied ffmpeg executable. AudioBusContractChecker uses ffmpeg only when a loudness contract is present, measures local files with network protocols disabled, and never normalizes source audio. Blender commands require an explicit executable, run checked-in scripts with `--disable-autoexec`, and write cleanup/export results only to a new output directory; opening files in Blender is still not a security sandbox. Godot UID cache, export preset, signal graph, shader budget, SpriteFrames, build size, and material scanners are static estimates; binary caches and runtime-generated state can be opaque. UID quarantine candidates are report-only and never auto-deleted or moved. Material override output is opt-in and contains standalone `.tres` copies, not live inheritance links. ScenePrefabSweeper's orphan list is heuristic because dynamic loads are not statically resolvable. Quarantine is plan-only unless `--apply` is specified; applied files are copied, hash/size verified, then moved (never deleted), and the manifest is retained. WowAddonPackager is also plan-only unless `--apply`; it packages only the selected `.toc`, statically listed/XML-loaded files, and exact `--include` paths into a new external ZIP. It does not execute Lua, fetch `.pkgmeta` externals, or publish. Review file paths and child output before sharing JSON, since local project details may be sensitive.

Windows ARM64, Android ARM64, and Linux ARM64 targets are intentionally not included. ExportMatrix accepts only `windows-x64`, `android-x86_64`, and `linux-x64`; it validates declarations but does not build artifacts or manage keys.

## Tests

Run the offline smoke suite from the repository root:

```powershell
py -3 -m unittest -v tests.test_ai_tools
```

The tests use checked-in synthetic fixtures and temporary output paths. They do not launch Godot, Blender, ffmpeg, Cargo, Lua, or a WoW client; Blender is mocked, and no dependency is downloaded.
