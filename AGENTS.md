# AGENTS.md - aitools entry point

This public repository provides runnable scripts, templates, harnesses, fixtures,
tutorials and vendored code, not a reference library; do not duplicate separate DevTools references.

## Choose only the relevant context

Read [README.md](README.md) for scope and [AI-INDEX](docs/AI-INDEX.md) for
routing. Search the generated catalog or [tool manifest](tools/manifest.json)
for only the selected entry; do not load both full generated indexes as
required reading. Read the specific domain guide and actual script/help.
Use [AGENT_GUIDE](docs/AGENT_GUIDE.md) and the prerequisites/resources guides
when relevant. Before editing a named file, read its root/ancestor AGENTS.md
and exact selected source; refresh only when its scope or identity changes.

For root-start sessions, choose the applicable scoped instructions (exact
synthetic commands are retained there):

- [Godot/GameGate](tools/godot/AGENTS.md) - static scene, combat fixture and artifact checks.
- [Testing/SoftGate, OpsForge, Agent Handoff](tools/testing/AGENTS.md) - selected policy, layout, diff and reviewed evidence.
- [WoW offline profile audit](harnesses/wow/AGENTS.md) - explicit declared client/Lua contract.
- [Windows lifecycle recorder and intake](harnesses/windows/qualification/AGENTS.md) - synthetic read-only intake, compile-only source and strict native fixture boundaries.

## Repository safety

- Windows targets Windows 11 x64 only; game tools target Godot 4 and Kotlin/C++ only.
- Retain licenses on vendored code; use local files and synthetic fixtures.
- Never commit secrets, private project records, raw logs, personal or host-specific
  data. Publish only sanitized generic inputs/evidence. Keep private work outside this repo.
- Find actual paths and flags in the manifest and tool help. Dry-run mutations
  when supported; require scoped authorization for destructive/packaging or native
  actions. Keep worktrees isolated; review command, checkout, output and fixture.
- Use documented exit codes per tool; a plan, summary or skipped/manual check
  cannot pass a required gate. Preserve full local reports, actual exit and traces.
  Before publishing, complete the applicable source, native and release checks;
  do not run the native fixed recorder/fixture on a host.
- After tool/resource changes, regenerate both indexes with
  python3 tools/utils/generate-manifest.py and
  python3 tools/utils/generate-ai-catalog.py.
  Update the relevant domain guide/template/vendor index and run
  bash tools/ci/run-all-checks.sh (and the Windows runner where applicable).

<!-- toolbox-contract:begin -->
## Toolbox handoff

Use the [shared Toolbox guide](https://github.com/SeanShaffer88/aitools/blob/main/docs/LOCAL-TOOLBOX.md) before planning a build, test, package check, or release check. Use the project's own instructions and pinned tool versions first.

- On a configured Windows workbench, run the local Toolbox status check and use the relevant Headroom preflight before a large job. For GateRunner, preview the project gate, review its commands and checkout, then run the reviewed gate. Without the workbench, use the same repository-native commands and report which Toolbox checks were not run.
- Delegate only named, reviewed checks. Pass the checkout and revision, the files or fixture, the expected result, and the evidence to return. Use Toolbox handoff for supported offline evidence checks. Do not give another worker release, publish, credential, or cleanup authority through a handoff.
- Reuse PublishPilot for release-file verification, PortableProfiles for portable launcher checks, and the project's documented tools for native tests. A helper result is evidence for that check only; it cannot waive any required project or release gate.
<!-- toolbox-contract:end -->
