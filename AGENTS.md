# AGENTS.md — required entry point for AI agents

**aitools** is a toolbox of runnable scripts, starter templates, harnesses,
fixtures, tutorials, and vendored code. It is not a reference library. Reference
articles belong in the separate DevTools library; do not duplicate them here.

## Read in this order

1. `README.md` — scope, quick start, top-level map.
2. `docs/AI-INDEX.md` — task routing for agents.
3. `docs/AI-CATALOG.json` — generated domain map and exact resource paths.
4. `docs/AGENT_GUIDE.md` — tool safety and invocation.
5. `tools/manifest.json` — authoritative list of runnable tools.
6. `docs/PREREQUISITES.md` and `docs/RESOURCES.md` when installation or external binaries matter.

## Hard constraints

- Windows support targets Windows 11 x64 only; do not add Windows ARM64 targets.
- Game development support is Godot 4 and Kotlin/C++ only. Do not add Unreal or Unity.
- Prefer local files. Third-party vendored code must retain its license.
- Do not put secrets in source, docs, logs, fixtures, or browser-delivered content.
- This repository is public. Publish generic inputs and sanitized test results. Keep private project handoffs in ProjectHandbook; keep raw logs and personal or machine-specific data out of Git.
- Do not add reference-library content that overlaps DevTools.

## Safe tool use

- Find tools in `tools/manifest.json`; do not guess names or flags.
- Read `--help` or `Get-Help` before running a tool.
- Dry-run mutations first (`--dry-run` / `-WhatIf`) when supported.
- Check exit codes: `0` success, `1` runtime failure, `2` usage error.
- Prefer PowerShell on Windows and Bash for cross-platform/CI workflows.

## Gamegate (local, read-only)

Run the actual CLI for static Godot scene checks, a synthetic combat-policy
fixture, or staged artifact integrity. These checks do not replace Godot
runtime or release qualification. See [the contract](docs/GAMEGATE.md).

```powershell
python -B tools/godot/gamegate.py check-scenes --root fixtures/godot/gamegate/project --json
python -B tools/godot/gamegate.py sim-combat --root fixtures/godot/gamegate --fixture combat.json --json
python -B tools/godot/gamegate.py verify-build --root fixtures/godot/gamegate --manifest manifest.json --json
```

Exit 0 = pass, 1 = findings, 2 = invocation/input/I/O error. Inspect the
single JSON envelope and exit code. No network requests or prompts.

## SoftGate (explicit local policy)

| Check | Actual invocation (from repository root) |
| --- | --- |
| Surface snapshot diff | python -I -B tools/testing/softgate.py check-surface --root fixtures/testing/softgate --policy surface-policy.json --json |
| Hygiene and test-file mappings | python -I -B tools/testing/softgate.py check-hygiene --root fixtures/testing/softgate --policy hygiene-policy.json --json |
| Layout, manifest and hashes | python -I -B tools/testing/softgate.py check-artifacts --root fixtures/testing/softgate --policy artifact-policy.json --json |
| Selected reported layout geometry | python -I -B tools/testing/softgate.py check-layout --root fixtures/testing/softgate --policy layout-policy.json --json |

Read [the policies and limits](docs/SOFTGATE.md) first. Exit 0 pass,
1 policy failure, 2 input/parse/I/O error. Only add --update-snapshot
to an explicitly reviewed surface update. No native project tests are waived.

## WoW declared-profile audit (offline, read-only)

    python -I -B harnesses/wow/toc_validator.py --audit --root fixtures/wow/audit/addon --toc AuditDemo.toc --profile-root fixtures/wow/audit/profile --profile profile.json --schema schema.json --inventory --json

See [the audit contract and synthetic examples](docs/WOW-ADDONS.md).
Use separately sourced client/build/interface and Lua evidence (the example
is not a real client). Exit 0 scoped pass, 1 findings, 2 input/parse/I/O.
No target Lua or SavedVariables execution; syntax/lint and real client gates
are separate and never waived.

## OpsForge (explicit local inputs)

| Check | Actual invocation (from repository root) |
| --- | --- |
| Change impact | python -I -B tools/testing/opsforge.py impact --root fixtures/testing/opsforge --diff changes.diff --policy impact-policy.json --json |
| Audit a diff | python -I -B tools/testing/opsforge.py diff-audit --root fixtures/testing/opsforge --diff changes.diff --policy audit-policy.json --json |
| Minimize synthetic repro | python -I -B tools/testing/opsforge.py minimize --root fixtures/testing/opsforge --fixture trace.json --json |
| Query ledger | python -I -B tools/testing/opsforge.py ledger query --root fixtures/testing/opsforge --ledger ledger.json --json |

See [the input contracts and append instructions](docs/OPSFORGE.md).
Supply a pre-generated textual Git diff; do not pass commands. Exit 0 pass,
1 finding, 2 input/parse/I/O error. Append only to an explicit approved
local ledger, not the checked-in example. No project gates are waived.

## Agent Handoff (reviewed local packet)

```powershell
python -I -B tools/testing/agent-handoff.py --root <checkout> --evidence-root <separate-private-folder> --request request.json --json
python -I -B harnesses/testing/test_agent_handoff.py --example
```

Read [the request contract](docs/AGENT-HANDOFF.md). Exit 0 means a matching
selected packet, 1 incomplete/stale evidence, 2 malformed/unsafe/input error.
Saved gate outcomes remain reported, not independently executed. Never share
a packet without reviewing its text for private data. No project gate is waived.

## Installer/portable lifecycle intake (read-only)

```powershell
python -B harnesses/windows/qualification/test_lifecycle.py --example
python -I -B harnesses/windows/qualification/qualification.py <absolute-local-evidence> --plan-sha256 <sha> --lifecycle-policy lifecycle-policy.json --lifecycle-policy-sha256 <sha> --lifecycle-observations lifecycle-observations.json --lifecycle-observations-sha256 <sha> --json
```

Read [the contract](harnesses/windows/qualification/LIFECYCLE.md). Exit 0
matching scoped reported evidence, 1 incomplete/mismatch, 2 unsafe/malformed
or I/O. The example is inert data only; no native installer is run. Keep
native case execution and release decisions in the reviewed product workflow.

The [fixed synthetic recorder source](harnesses/windows/qualification/fixed-lifecycle/README.md) has a compiler-only source check:

`python -B harnesses/windows/qualification/fixed-lifecycle/test_fixed_lifecycle_source.py`

Never invoke the native recorder or fixture on the host; native execution
requires separately approved guest, account, package and policy evidence.

## Keep the indexes current

After changing tools or resources, regenerate both indexes:

```bash
python3 tools/utils/generate-manifest.py
python3 tools/utils/generate-ai-catalog.py
```

Update the relevant domain guide, `templates/README.md` or `vendor/README.md`
when their coverage changes. Run `bash tools/ci/run-all-checks.sh` before
publishing.

<!-- toolbox-contract:begin -->
## Toolbox handoff

Use the [shared Toolbox guide](https://github.com/SeanShaffer88/aitools/blob/main/docs/LOCAL-TOOLBOX.md) before planning a build, test, package check, or release check. Use the project's own instructions and pinned tool versions first.

- On a configured Windows workbench, run the local Toolbox status check and use the relevant Headroom preflight before a large job. For GateRunner, preview the project gate, review its commands and checkout, then run the reviewed gate. Without the workbench, use the same repository-native commands and report which Toolbox checks were not run.
- Delegate only named, reviewed checks. Pass the checkout and revision, the files or fixture, the expected result, and the evidence to return. Use Toolbox handoff for supported offline evidence checks. Do not give another worker release, publish, credential, or cleanup authority through a handoff.
- Reuse PublishPilot for release-file verification, PortableProfiles for portable launcher checks, and the project's documented tools for native tests. A helper result is evidence for that check only; it cannot waive any required project or release gate.
<!-- toolbox-contract:end -->
