# Testing

## Test a project

- `tools/testing/run-gdunit.sh` runs gdUnit4 tests when the project has the addon,
  otherwise it reports its headless validation fallback.
- `tools/testing/golden-diff.(ps1|sh)` compares command output with a checked-in snapshot.
- `tools/testing/fuzz-json.(ps1|sh)` feeds deterministic JSON boundary cases to a CLI via stdin.
- [Failure Brief](FAILURE-BRIEF.md) points to the first recognized error in a
  saved GateRunner run without executing the log or marking the gate passed.
- [Synthetic diagnostic redaction fixture](../fixtures/testing/diagnostic-redaction/README.md)
  checks fixed literal canaries and public context in consumer-reported synthetic results;
  it is not a redactor and never runs a target.
- [Prep Cache](PREP-CACHE.md) reuses a synthetic fixture index, not a test result.
- [SoftGate](SOFTGATE.md) checks explicit local API/CLI snapshots, source hygiene,
  test-file presence, and artifact manifests without running target code.
- [OpsForge](OPSFORGE.md) inspects pre-generated diffs, minimizes bounded data
  fixtures with built-in predicates, and appends/queries a local regression ledger.
- [Agent Handoff](AGENT-HANDOFF.md) composes a local selected-source onboarding
  packet from reviewed Git identity, rules, ctxslice and saved gate evidence.
- [Synthetic archive integrity fixture](ARCHIVE-INTEGRITY-FIXTURE.md) prepares
  tiny fixed ZIP/CBZ inputs and checks reported outcomes against the resulting
  transactional folder tree; it does not run the extractor.
- [Optional MCP SDK smoke check](../harnesses/testing/mcp-sdk-smoke/README.md) checks fixed local server discovery and read-only calls through an existing official Python client SDK; it does not install the SDK.
- [Bounded synthetic loopback peer](../harnesses/testing/bounded-loopback-peer/README.md) tests actual client wire I/O with an owned local port and fixed fixtures, not a live model/service.
- [Synthetic terminal evidence chunks](../harnesses/testing/terminal-evidence-chunks/README.md) verifies exact bounded transcript bytes against an independent SHA-256; it does not establish native qualification or operate a guest.
- [Optional Linux search CLI parity](../harnesses/testing/search-cli-parity/README.md) compares explicitly selected ripgrep-style executables with synthetic files, isolated processes and measured matched outputs; it does not qualify Windows.
- [Fixed portable CLI smoke checks](../harnesses/testing/portable-cli-smoke/README.md) compare reviewed DuckDB, rumdl, fq, OxiPNG and StyLua executables on generated synthetic inputs only.
- [Synthetic CLI handoff contract](../harnesses/testing/icm-cli-contract/README.md) checks a reviewed executable against fictional context and receipt pins, stale-digest refusal, and unchanged fixture bytes; resource decisions are simulated.
- [Exact consumed-marker roster comparison](../harnesses/testing/consumed-marker/README.md) checks a single declared removal between pinned complete roster observations; it does not observe a filesystem or run a target.
- [Bounded batch plan checks](../harnesses/testing/consumed-marker/BOUNDED-BATCH.md) compare pinned delta rosters and model entry boundaries and interruption decisions without performing copies.
- [Literal preference projection](../harnesses/testing/literal-preference-projection/README.md) returns only reviewed scalar states, presence or finite nested JSON list observations from bounded literal bytes; it does not read files or verify effective runtime preferences.
- [Async single-flight recovery fixture](../harnesses/testing/async-single-flight/README.md) exercises trusted in-process adapters with synthetic overlap, failed work, later recovery and completion-callback failures; it does not prove native scheduling or cancellation.
- Domain-specific harnesses live in `harnesses/`; runnable examples are in `tutorials/`.

## Test this repository

Run the unified local suite:

```bash
bash tools/ci/run-all-checks.sh
```

On Windows, run `pwsh -NoProfile -File tools/ci/run-all-checks.ps1`. GitHub Actions
invokes these same platform-specific runners through `.github/workflows/ci.yml`;
the workflow provisions Python and declares no extra test gates of its own.

Before any test starts, each runner invokes `tools/ci/check-prerequisites.py`
to report missing or outdated requirements together. See the [suite-specific
version table](PREREQUISITES.md#6-repository-cross-repo-suite). The Linux
runner needs Cargo/Rust for synthetic BLAKE3 parity; its first build may fetch
the locked crates. The Windows runner additionally runs Windows-only FreezeLab,
copy-safety, and NTFS rename checks. A Linux host cannot substitute for those
platform checks. The suites cover Bash syntax, manifests, WoW, Windows x64,
Godot/Android, PortableApps, Web, SQLite/services, CLI/TUI, core utilities,
release helpers, and CI parity/recovery checks. They do not replace
project-specific end-to-end testing in the actual target environment.

## Test bench readiness

Run [Test Bench Preflight](TEST-BENCH-PREFLIGHT.md) before a long VM or emulator test. It does not replace a native test.

## Read back guest speech without opening a microphone

For a short synthetic WAV recording, use the [Windows speech readback
harness](../harnesses/windows/speech-readback/README.md). It provides a
local transcript and confidence for inspection. A transcript is not by
itself a screen-reader pass or proof of the recording source.

## Check the Windows display bench

Use the [display inventory harness](../harnesses/windows/display-inventory/README.md)
to check extended monitor geometry and actual effective DPI before a mixed-DPI
app test. Use optional bounded stability samples before a transition test;
a stable bench result does not measure product transitions. Window layout
and input require their own verification.

## Qualify a Windows application with reviewed synthetic evidence

Use the [typed lifecycle intake](../harnesses/windows/qualification/LIFECYCLE.md)
for reviewed scoped installer/portable state and exact process-chain observations.
It does not run the fixture or replace product qualification.

Use the [Windows qualification lab](../harnesses/windows/qualification/README.md)
for exact artifact/receipt intake, a fixed synthetic native smoke, and the
[optional native observers (installer and fixed-chord receipt)](../harnesses/windows/qualification/observers/README.md).
The intake does not run a product or approve a release. Actual install/upgrade/
removal and physical/accessibility tests still need a project-specific fixture.
The observer scripts require fresh native calibration in a disposable guest;
source-only checks are not a no-flash result.

## FileTypeTestPack

Use [FileTypeTestPack](FILETYPE-TEST-PACK.md) for a small deterministic synthetic file corpus with exact expected properties and separate independent oracle receipts. No sample execution or product qualification claim.
