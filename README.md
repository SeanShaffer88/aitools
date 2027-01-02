# aitools

AI-ingestible toolbox of runnable developer resources: scripts, templates,
harnesses, fixtures, tutorials, and vendored code. Covers Windows 11 x64,
Godot 4 and Android Kotlin/C++, WoW addons, Web APIs, SQLite, CLI/TUI,
PortableApps, asset processing, localization, testing, and release tooling.

**On this page:** [Start here](#get-started) · [Guide](#help-and-reference)

## Get started

This is a toolbox, not a reference article library. The separate DevTools
library holds reference material. See [the resource policy](docs/RESOURCES.md).

Use the [ChatGPT Toolbox quick start](docs/CHATGPT-QUICKSTART.md) to choose
a tool, or search the [compact tool catalog](docs/AI-CATALOG.min.json).

### Pick a validation helper

At project kickoff or when you resume work, start with the
[AI index](docs/AI-INDEX.md). Use the helper that fits the next check:

| Task | Helper |
| --- | --- |
| Select a reviewed recipe | [Tool Dispatcher](docs/TOOL-DISPATCHER.md) |
| Hand off one reviewed offline evidence check | [Local Helper Handoff](docs/LOCAL-HELPER-HANDOFF.md) |
| Suggest checks for a Git change | [Change-to-Check Planner](docs/CHANGE-TO-CHECK.md) |
| Check test-bench facts before a long run | [Test Bench Preflight](docs/TEST-BENCH-PREFLIGHT.md) |
| Check required results in an existing report | [JUnit evidence checker](docs/JUNIT-EVIDENCE.md) |
| Run the steps in a reviewed `gate.toml` | [GateRunner 0.1.3 on PyPI](https://pypi.org/project/gaterunner/0.1.3/) |
| Find the first diagnostic in a failed GateRunner step | [Failure Brief](docs/FAILURE-BRIEF.md) |
| Review helper platforms, requirements, write boundaries, and test evidence | [Build/release tool review](docs/BUILD-RELEASE-TOOL-REVIEW.md) |
| Test registry APIs with synthetic private-file keys | [Private registry-file fixture](harnesses/windows/private-registry-hive/README.md) |
| Intake reviewed Windows qualification evidence | [Windows qualification lab](harnesses/windows/qualification/README.md) |
| Reduce previously collected UI Automation observations offline | [UIA observation reducer](harnesses/windows/uia-observation-reducer/README.md) |
| Plan a bounded offscreen GPU fixture | [D3D11 synthetic workload](harnesses/windows/d3d11-bounded-fixture/README.md) |
| Generate and verify original synthetic file-type fixtures | [FileTypeTestPack](docs/FILETYPE-TEST-PACK.md) |
| Check a local MCP server with the official Python client SDK | [MCP SDK smoke check](harnesses/testing/mcp-sdk-smoke/README.md) |
| Test HTTP client framing and deadlines with real synthetic loopback I/O | [Bounded loopback peer](harnesses/testing/bounded-loopback-peer/README.md) |
| Recover a bounded synthetic receipt from numbered terminal lines | [Terminal evidence chunks](harnesses/testing/terminal-evidence-chunks/README.md) |
| Check exact synthetic context, receipt identity and stale-digest refusal against a reviewed CLI | [Synthetic CLI handoff contract](harnesses/testing/icm-cli-contract/README.md) |
| Format reviewed claim/source records as cited Markdown and LaTeX source (no PDF) | [Cited report source export](harnesses/writing/cited-report-source/README.md) |
| Reuse a prepared synthetic fixture index | [Prep Cache](docs/PREP-CACHE.md) |
| Check textual scenes, synthetic fantasy combat or artifact integrity | [Gamegate](docs/GAMEGATE.md) |
| Compare a software surface snapshot, inspect hygiene, or check artifact layout | [SoftGate](docs/SOFTGATE.md) |
| Check synthetic ZIP/CBZ extraction outcomes | [Archive integrity fixture](docs/ARCHIVE-INTEGRITY-FIXTURE.md) |
| Compare synthetic descriptor I/O and SQLite catalog costs | [Synthetic library benchmarks](harnesses/profiling/synthetic-library/README.md) |
| Check metadata parser parity and read/seek accounting on synthetic tags | [Optional synthetic tagged-audio fixtures](harnesses/profiling/synthetic-tagged-audio/README.md) |
| Compute diff impact, audit scope, reduce a synthetic repro, or query a regression ledger | [OpsForge](docs/OPSFORGE.md) |
| Test touch ownership and save handling in a Godot fixture | [Android interruption replay](docs/ANDROID-INTERRUPTION-REPLAY.md) |

Read the helper's prerequisites and limits. In the project handoff, record the
check you ran, what it proved, and what remains open. A fixture or report check
does not replace a required device or release test unless it verifies the same
behavior.

## Quick starts

```powershell
pwsh -NoProfile -File .\tools\wow\new-wow-addon.ps1 -Name CombatPulse -Dir .\CombatPulse -Template modular
pwsh -NoProfile -File .\tools\windows\new-win-project.ps1 -Lang rust -Dir .\MyWinApp
pwsh -NoProfile -File .\tools\godot\new-godot-project.ps1 -Template starter-2d-game -Dir .\MyGame
pwsh -NoProfile -File .\tools\web\new-web-starter.ps1 -Template fastapi-python -Dir .\MyApi
```

## Help and reference

<details>
<summary>Usage and troubleshooting</summary>

## Start here

AI agents: read [AGENTS.md](AGENTS.md), then [the AI index](docs/AI-INDEX.md).
Search [the generated AI catalog](docs/AI-CATALOG.json) for resource paths and
[the tool manifest](tools/manifest.json) for runnable commands. Before running a
tool, read its help. Dry-run mutations when supported. Exit codes: `0` success,
`1` runtime failure, `2` usage error.

## Main domains

- **Windows 11 x64:** 12 language kits; WinUI 3, Avalonia, Tauri v2, WPF;
  MSIX, WiX v4, NSIS, Inno Setup; service, tray, and scheduled-task starters.
- **Game development:** Godot 4 and Kotlin/C++ only. Includes Godot starters,
  shaders, GDExtension, Android JNI, audio/physics, and WoW addon resources.
- **Web:** static HTML, Vite/TypeScript/Tailwind, Express, FastAPI, and
  linux/amd64 Docker/Compose starters.
- **Core tooling:** SQLite, CLI/TUI, localization, save migration, profiling,
  tests, userstyles, asset processing, and publishing.

- [JUnit evidence checker](docs/JUNIT-EVIDENCE.md): verify required results in an offline test report.

- [Tool Dispatcher](docs/TOOL-DISPATCHER.md): select one reviewed validation recipe without running it.
- [Change-to-Check Planner](docs/CHANGE-TO-CHECK.md): suggest tests from changed paths without dropping required checks.

## Validate and refresh indexes

Run the full local suite with `bash tools/ci/run-all-checks.sh`; Windows users can
run `pwsh -NoProfile -File tools/ci/run-all-checks.ps1`. The repository CI is
`.github/workflows/ci.yml`.

After changing tools or resources, regenerate both indexes:

```bash
python3 tools/utils/generate-manifest.py
python3 tools/utils/generate-ai-catalog.py
```

## Licensing

Repository-authored code is MIT-licensed; see [LICENSE](LICENSE). Vendored
packages retain their own license files next to the code.

</details>

<details>
<summary>Build, tests and automation</summary>

## Repository map

| Path | Contents |
| --- | --- |
| `AGENTS.md`, `llms.txt` | Agent rules and compact LLM entry point |
| `docs/AI-INDEX.md`, `docs/AI-CATALOG.json` | Curated domain routing and generated resource inventory |
| `tools/` | PowerShell, Bash, and Python tools; `tools/manifest.json` is authoritative |
| `templates/` | Copyable project starters, workflows, configs, and app/game kits |
| `harnesses/` | Offline validators and executable tests |
| `fixtures/` | Positive/negative inputs and test data |
| `tutorials/` | Runnable walkthroughs and verification scripts |
| `vendor/` | Third-party code with adjacent licenses and original aitools libraries |
| `docs/` | Domain guides, setup, safety, and troubleshooting |

</details>

- [Folder-export CLI contract tests](docs/FOLDER-EXPORT-CLI-TESTS.md): Run a trusted exporter against synthetic files without using project data.
