# DevTools Agent Guide

This guide is the tool-use contract for Claude, ChatGPT, and other local coding agents. It complements—not replaces—[`AGENTS.md`](AGENTS.md), which contains repository safety and contributor rules. For domain knowledge, start at [`INDEX.md`](INDEX.md), follow the selected domain's start entry, and read its `AGENTS.md` when present.

## Repository layout and routing

This repository already has established domain folders and manifest references. Do not duplicate or move them into a second `windows/`, `godot/`, `wow/`, `userscripts/`, or `shared/` tree. Use this guide as the cross-domain router: domain instructions remain canonical, while the shared contract lives in `schemas/`, the AI report helpers in `ai_tools/agent_reports.py`, and PowerShell common helpers in `lib/`.

| Task | Start here |
| --- | --- |
| Windows host, packaging, PE/DLL, SDK, runtime, diagnostics | [`README.md`](README.md), [`toolkit.json`](toolkit.json), PowerShell entry points in the repository root |
| Godot project and game-art checks | [`ai_tools/README.md`](ai_tools/README.md), then [`godot/AGENTS.md`](godot/AGENTS.md) and [`godot/README.md`](godot/README.md) |
| WoW addons and Lua | [`wow-addons/AGENTS.md`](wow-addons/AGENTS.md), [`wow-addons/README.md`](wow-addons/README.md), plus the TOC/XML/Lua checks and plan-first packager below |
| Userscripts | [`development/templates/userscripts/`](development/templates/userscripts/), [`development/samples/userscript/`](development/samples/userscript/), and `userscript-metadata-checker` |
| Shared reports, privacy checks, regression evidence, and repo checks | [`schemas/agent-tool-result-v1.schema.json`](schemas/agent-tool-result-v1.schema.json), [`ai_tools/agent_reports.py`](ai_tools/agent_reports.py), [`workflow_tools/README.md`](workflow_tools/README.md), and [`tests/README.md`](tests/README.md) |

The current utility set already covers much of the requested toolbox: Godot scene/resource/signal/headless/art checks; WoW TOC/XML/Lua static checks and plan-first local ZIP packaging; PE inspection; artifact hashing/comparison; and private-data scanning. [`ai_tools/README.md`](ai_tools/README.md) and the root [`README.md`](README.md) are the complete command inventories. `Get-PolicyDiagnostics.ps1` classifies caller-supplied access/sharing/policy failure evidence and records limited target metadata, but does not find a live lock owner or determine effective ACL access. No generic host-wide cache deletion tool exists: cache catalogs verify explicit local entries without removing them, and `GodotUidCacheAuditor` is report-only. `ScenePrefabSweeper` can move selected project orphans to a new external quarantine after review, but those candidates are not caches. Keep these boundaries explicit rather than substituting broad destructive cleanup.

## Invocation and output contract

### Python AI utility dispatcher

Use the repository root as the working directory. The standard-library tools need no package installation or network access.

```powershell
py -3 -m ai_tools --help
py -3 -m ai_tools toolchain-lock --help
py -3 -m ai_tools --json userscript-metadata-checker .\development\samples\userscript
py -3 -m ai_tools godot-test-harness --help
```

The machine-readable index of every `ai_tools` command — command name, module, guide, purpose, and the shared envelope/exit-code contract — is [`ai_tools/manifest.json`](ai_tools/manifest.json); `tests/test_toolkit_contract.py` guards it against the dispatcher registry, `toolkit.json`, and `VERSION` drift.

The unified `ai_tools` dispatcher emits JSON by default and accepts `--json` before or after a command. `--text` behavior is tool-specific: consult that command's guide; some legacy helpers render text while others pretty-print JSON. Supplying `--json` and `--text` together is an error. Each command supports `--help`; use its linked guide for required arguments, scope limits, and execution acknowledgements.

Agent-facing JSON reports use the envelope in [`schemas/agent-tool-result-v1.schema.json`](schemas/agent-tool-result-v1.schema.json):

- `schemaVersion`: integer `1`.
- `tool`: stable command-family name.
- `status`: `pass`, `issues`, `fail`, `error`, `unknown`, or `not_run`.
- `summary`: one short string for the overall outcome.
- `issues`: normalized array; every issue contains `file`, `line`, `rule`, `severity`, `message`, and `fix_hint`. `file`, `line`, and `fix_hint` may be `null` when inapplicable. Extra evidence is kept in `details`.
- Legacy fields such as `valid`, `findings`, `checks`, and tool-specific evidence remain available for compatibility.

Example (warning-only scan; warnings do not imply a failing exit code):

```json
{
  "schemaVersion": 1,
  "tool": "UserscriptMetadataChecker",
  "status": "issues",
  "summary": "UserscriptMetadataChecker: 1 issue(s) — 0 error(s), 1 warning(s), 0 info.",
  "valid": true,
  "issues": [
    {
      "file": "example.user.js",
      "line": 4,
      "rule": "BroadMatchPattern",
      "severity": "warning",
      "message": "The script matches a very broad set of pages.",
      "fix_hint": "Narrow @match to the specific hosts and paths required."
    }
  ]
}
```

**New agent-facing utilities** use exit codes `0` = pass (warnings may still be present), `1` = invalid input/runtime/IO error, and `2` = error-severity finding or policy/drift failure. Older utilities preserve published exit codes for compatibility—commonly `0`/`2`/`125`, with some commands also using `3` for unknown/not-performed or `124` for timeout. Read the individual guide before automating a legacy command. For legacy setup failures, the JSON error object may be written to stderr; inspect both output streams and always check the process exit code.

### Windows PowerShell helpers

Use PowerShell 7 and the documented `-Json` switch where provided. Keep executable paths and arguments explicit; avoid shell command strings.

```powershell
pwsh -NoProfile -File .\Get-DevEnvironment.ps1 -Json
pwsh -NoProfile -File .\Get-DllInfo.ps1 -Path .\build\Example.dll -Json
pwsh -NoProfile -File .\Test-WowAddon.ps1 -AddonPath .\MyAddon -InterfaceVersion 110200 -Json
```

PowerShell helpers have established per-tool exit conventions and often set `$LASTEXITCODE`; they are not all normalized to `0`/`1`/`2`. See the exact helper entry in [`README.md`](README.md), run `Get-Help .\Test-Package.ps1 -Detailed` (substitute the selected script path), and inspect the JSON `status`, `valid`, `findings`, `error`, and retained evidence fields before deciding what to do next. `Unknown`, `Blocked`, `NotPerformed`, timeouts, missing evidence, or incomplete hashes are not passes.

## Tool routing by requested capability

### Windows, toolchain, and artifacts

| Need | Invoke | Notes |
| --- | --- | --- |
| Capture/compare resolved PATH order, executable hashes, and PE architecture | `py -3 -m ai_tools toolchain-lock --capture .\toolchain-lock.json --tool python=python --tool git=git --json`; later `py -3 -m ai_tools toolchain-lock --compare .\toolchain-lock.json --json` | Capture creates a **new** lock only; it never executes the resolved tools. Lock contents include local paths—review before sharing. |
| Read-only environment inventory | `pwsh -NoProfile -File .\Get-DevEnvironment.ps1 -Json` | Safe version probes are documented in the helper. This is an inventory, not a drift lock. |
| Inspect PE architecture/imports/exports | `pwsh -NoProfile -File .\Get-DllInfo.ps1 -Path .\build\Example.dll -Json` | Does not load the inspected image; export identity is not ABI certification. |
| Package inventory/hash and declared architecture checks | `Get-Help .\Test-Package.ps1 -Detailed` | Read full help before supplying a manifest or strict policy. |
| Build/artifact evidence comparison | `Get-Help .\Compare-DevBuild.ps1 -Detailed` | Captures only explicitly selected inputs/outputs; it does not rebuild. |
| Diagnose supplied access/sharing/policy failure evidence | `Get-Help .\Get-PolicyDiagnostics.ps1 -Detailed` | Never executes supplied evidence. A sharing-violation classification does not identify the live handle owner; ACL output is aggregate metadata, not effective access. |
| Search for likely secrets and private paths | `pwsh -NoProfile -File .\Find-PrivateData.ps1 -Path .\src -Json` | Bounded heuristic scan; report uses invocation-local file ordinals and omits source text/paths. It does not sanitize arbitrary reports. |
| Verify an explicit offline cache catalog | `pwsh -NoProfile -File .\resources\Test-CacheCatalog.ps1 -CatalogPath .\resources\cache\catalog.json -Json` | Hash/provenance check only; no network access and no cache deletion. |
| Find a live lock owner, determine effective ACL access, or prune arbitrary host caches | **No generic tool is available.** | Do not retry destructive actions or delete broad `build/`, `target/`, `dist/`, temp, or cache paths. Scope any future cleanup to an explicit project-owned allowlist and reviewed quarantine. |

### Godot and game assets

```powershell
$GodotProject = 'C:\Projects\ExampleGame'
py -3 -m ai_tools asset-health-guard "$GodotProject" --json
py -3 -m ai_tools autoload-signal-graph-validator "$GodotProject" --json
py -3 -m ai_tools godot-test-harness "$GodotProject" --inspect --json
py -3 -m ai_tools atlas-bleed-checker --help
py -3 -m ai_tools spriteframes-sync-validator --help
```

Use `scene-diff` for text scene/resource deltas, `signal-flow-spy` and `input-map-auditor` for static checks, `scene-prefab-sweeper` for reference/orphan analysis, `godot-uid-cache-auditor` for report-only import-cache candidates, and `headless-determinism-auditor`/`node-leak-snapshotter` for explicit engine probes. For a detected Godot project orphan, this is a plan-only quarantine followed by an explicitly reviewed apply (use the exact relative candidate path from the first report):

```powershell
$Quarantine = Join-Path $env:TEMP 'godot-orphan-review'
py -3 -m ai_tools scene-prefab-sweeper "$GodotProject" --engine godot --quarantine "$Quarantine" --select 'art/unused.png' --json
# Only after confirming the candidate and destination:
py -3 -m ai_tools scene-prefab-sweeper "$GodotProject" --engine godot --quarantine "$Quarantine" --select 'art/unused.png' --apply --json
```

This moves selected orphan candidates to a new external quarantine after copy/hash verification; it is not a cache cleaner and never deletes. Commands that run Godot project code require `--allow-project-code`; this is an acknowledgement, not a sandbox. Follow each tool's guide for output-directory and quarantine rules.

### WoW addons and Lua

```powershell
$Addon = 'C:\Projects\ExampleAddon'
$InterfaceVersion = 110200
$SavedVariables = 'C:\Users\Example\SavedVariables.lua'
$AddonZip = Join-Path $env:TEMP 'ExampleAddon-review.zip'
py -3 -m ai_tools toc-manifest-linter "$Addon" --interface $InterfaceVersion --json
py -3 -m ai_tools addon-memory-taint-auditor "$Addon" --json
py -3 -m ai_tools saved-variables-inspector "$SavedVariables" --json
pwsh -NoProfile -File .\Test-WowAddon.ps1 -AddonPath "$Addon" -InterfaceVersion $InterfaceVersion -Json
py -3 -m ai_tools wow-addon-packager "$Addon" --interface $InterfaceVersion --include 'art/icon.tga' --output "$AddonZip" --json
# Only after reviewing the plan and exact file list:
py -3 -m ai_tools wow-addon-packager "$Addon" --interface $InterfaceVersion --include 'art/icon.tga' --output "$AddonZip" --apply --json
```

The packager is plan-only by default, validates the selected TOC/XML graph, packages only the TOC load graph plus exact `--include` paths, and refuses existing outputs or destinations inside the source tree. It does not execute Lua, fetch `.pkgmeta` externals, discover dynamic assets, or upload the ZIP; review its `files[]` report before `--apply`. Use exact addon-relative paths instead of globs.

Use `addon-api-compat-checker` only as an advisory catalog. The older `wow-addons/tools/check-addon.py` is text-only and less bounded; prefer the JSON AI linter and PowerShell checks for agent workflows. `Test-WowLua.ps1` requires a matching explicit client profile and compatible Lua interpreter; executing a harness requires its trust switch. `New-WowDiagnosticsAddon.ps1` is a narrow scaffold that writes only to a new destination outside `Interface/AddOns`, after checking an explicit client profile. Static checks do not establish in-client taint behavior or API availability. No tool here launches the WoW client.

For release publishing, follow [`wow-addons/docs/09-packaging-and-distribution.md`](wow-addons/docs/09-packaging-and-distribution.md) and its checklist. The documented BigWigs `release.sh` can execute build/external steps and upload to distribution sites; do not run it or publish without explicit authorization. The local packager is deliberately non-publishing and requires explicit paths for assets not statically referenced.

### Userscripts

```powershell
py -3 -m ai_tools userscript-metadata-checker .\development\samples\userscript --json
```

The userscript checker validates the metadata header and emits line-numbered advisory checks for broad grants, remote requirements, unsafe HTML sinks, dynamic code, and related patterns. It never executes JavaScript or fetches dependencies.

### Shared privacy and regression evidence

```powershell
$Project = 'C:\Projects\ExampleProject'
py -3 -m ai_tools portable-env-auditor "$Project" --json
pwsh -NoProfile -File .\Find-PrivateData.ps1 -Path .\src -Json
Get-Help .\Compare-DevBuild.ps1 -Detailed
Get-Help .\Compare-UiSnapshot.ps1 -Detailed
python tests/check_knowledge.py
```

`Find-PrivateData.ps1` is a bounded heuristic scanner that omits source text and paths from its report; file ordinals are local to that invocation. It does **not** scrub arbitrary report files. The shared PowerShell helper has result-text redaction, while the AI JSON envelope standardizes shape rather than redacting project data. For toolchain/build/UI regression evidence, use `Compare-DevBuild.ps1`, `Compare-UiSnapshot.ps1`, or a domain-specific validator with explicit inputs; do not treat a raw text diff as a regression verdict. Review local paths and report content before sharing.

## Safety and interpretation

1. Read the selected command's guide and the domain instructions first. Do not infer install, network, device, VM, or project-code permission from a tool being present.
2. Prefer read-only scans and `--dry-run`; review a complete JSON report before choosing `--apply`, `--force`, `--allow-project-code`, `--allow-build-scripts`, or another explicit trust boundary.
3. Never overwrite an existing output unless the tool's docs explicitly say it is safe. Many generators require a new destination.
4. A nonzero exit is not a result summary by itself. Preserve stdout, stderr, exit code, and any evidence file; parse the canonical JSON envelope when present.
5. Treat `Unknown`, `NotPerformed`, heuristic, advisory, timeout, truncated output, and missing evidence as distinct from pass. Static checks do not certify runtime behavior, security, accessibility, licensing, or deployment readiness.
6. Reports, toolchain locks, logs, paths, screenshots, and dumps may contain personal or project-sensitive data. Review/redact before pasting them into chat.
