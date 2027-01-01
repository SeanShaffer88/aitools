# Windows qualification lab

This folder provides a bounded evidence intake and one **fixed synthetic native
smoke** for Windows 11 x64. It does not issue a release verdict, remotely operate
a VM, run arbitrary product executables, elevate, manipulate global keyboard
settings, or certify a tool from an untrusted declaration.

## Runbook: real application qualification

1. Isolate independent work in a clean checkout. Record the exact commit and
   tree, reviewed release stage/receipt, and trusted hashes of **every** installer,
   portable package and candidate payload. Use independently reviewed source/release provenance for
   revision and release evidence; do not rebuild or substitute the artifact
   after testing.
2. Review the app's supported installation scope, product identity, install
   locations, CLI/UI semantics and expected upgrade behavior. Define a
   project-specific **named fixture**, with exact baseline and candidate inputs,
   a bounded per-case timeout, preconditions, actions, expected outputs, cleanup
   and concrete pass/fail checks. Hash the definition. Use the supplied **inert**
   example, not an arbitrary command list. This lab intentionally doesn't
   execute project fixtures: a reviewed project-specific runner must do that.
3. Reserve one disposable Windows 11 x64 interactive guest; confirm host VM
   headroom, powered-off state, known guest ID, fresh known checkpoint, no
   network/clipboard/drag/drop/shared folders/USB passthrough. Mount only the
   reviewed exact artifact+fixture bytes on read-only optical media. Inspect
   machine-readable VM config independently; the in-guest guard does not prove
   those host isolation facts. Use a standard user token unless an explicit
   supervised UAC case. No uncontrolled real host installs, registry edits,
   process termination, system input, or credential access.
4. Execute the fixture in the lab, retain raw evidence. Do not mutate existing
   user profiles, live captures or personal files. Use invented sentinel
   content, per-run scratch, safe close before removal/move and exact process
   identity checks. Hash preserved files rather than assuming survival. Record
   OS build, architecture, display inventory, token, network isolation, package
   hash, applied timeout, process result, observed evidence and limits.
5. Verify exact bytes again. Use the observation intake below, then the release
   control workflow to **independently review** each raw receipt. A declared
   pass is not an independent conclusion. If one check fails, preserve the
   failure, isolate it and review the affected candidate; never promote stale
   native evidence for changed bytes. Hash evidence after closing handles;
   never copy personal desktops, credentials, private product data or raw logs
   into a public patch. Stop exact owned test children gracefully; shut down
   guest through ACPI, detach optical/serial, verify slot free.

### Acceptance dimensions

| Dimension | Actual candidate evidence to collect | What is not equivalent |
|---|---|---|
| Clean install | Exact package on clean guest; operation exit/result; installed payload SHA; expected registration, scope, launch and files; ordinary identity | Extracting package or checking manifest only |
| Upgrade | Real released baseline installed first; seed and hash synthetic data/settings; perform documented idle/running upgrade; prove old/new PID/exit and version/hash; restore intended process state; compare retained settings and data; test applicable busy/rollback behavior | Installing only on clean guest; comparing source code |
| Uninstall | Invoke actual documented Windows removal; process exit; owned registration/files removed, user data retained per policy; no unintended app launch; reboot requirement recorded | Deleting install folder; checking uninstall registration alone |
| Tray | Actual Explorer notification area single/right click and requested keyboard route; visible menu and relevant action, dismissal and actual output | Calling a UI handler directly |
| Hotkey (native message) | Exact candidate HWND/PID and message identity; dispatch result, second invocation/cancellation and actual action output; registered key/conflicts if tested | Pure event-handler unit test |
| Owned fixed-chord control | [Bounded own-window native receipt observer](observers/README.md#fixed-chord-native-receipt-observer) with exact synthetic guest precondition, matching tuple and cleanup | Registration success alone, another product's behavior, identity of a blocking app, physical key proof |
| Hotkey (physical) | Actual key delivery, foreground/background and OS hotkey conflict checks; actual outcome, relevant keyboard conditions | WM_HOTKEY injection, synthetic keyboard in a guest, OSK; record these separately |
| DPI | Actual mixed-DPI display/monitor inventory and window moves, negative-origin/clamp, before/after physical bounds and crops; keyboard/accessibility at selected scales; restore guest values | One DPI figure, offscreen rendering alone |
| Accessibility | Independent UIA inspection, expected role/name/state, keyboard order, focus visible, activation/escape and Narrator result if required | An internal AccessibleName property or screenshot alone |
| UAC | Supervised actual secure-desktop and standard-user behavior, intended prompt/decline/approve results, identity and no unattended bypass | Admin shell, simulated dialog or process integrity alone |
| Portable | Actual PAF installer/launcher or actual portable ZIP; upgrade and relocate with Data/hashes; run in new location; verify moved and explicit external paths; no recreated old location; graceful shutdown | Archive extraction or verifying PortableApps metadata only |
| Crash recovery | Controlled failure only in disposable isolated fixture; identify owned PID and synthetic data, pre-crash state, interrupt at reviewed point, actual restart/recovery, retained hashes and absence of silently duplicated work | Manually editing a state file without actual crash, fixture-only process scenario claimed as product proof |
| Console visibility | Exact owned process tree and bounded observer; calibrate on known visible/hidden synthetic controls; distinguish style visibility/cloaking, callback failures and sampling gaps; preserve timestamped counts | Watching once or assuming hidden command-line flags prevent all console flashes |
| First render | Exact owned Setup PID/image, visibility and actual window crop, bounded first-visible observation, first pixels/usable UI and timing; preserve observer coverage/limitations | Only final UI screenshot, process start time |

Define each required check separately, including baseline package identity and
signals. The reviewed plan binds the primary artifact for a check; include the
baseline artifact in the plan allow-list and record it in the reviewed check
definition and raw receipt. Reuse actual evidence only for exact reviewed
scope. When blocked, mark skipped/not-run with a reason in the project's
separate check definition/review record. Untested checks never become passing.

### Existing tools, not duplicate implementations

Use already reviewed source-structure validators, offscreen synthetic UI
self-tests, display inventory, speech readback, and portable-launcher
validators where available. In a broader developer-tool collection these may
be named `validate_win_gui.py`, `validate_win_installers.py`,
`validate_win_kits.py`, `offscreen_win32.py`, display inventory, speech
readback, or PortableProfiles. They are optional complementary tools, not
bundled dependencies of this standalone harness. Inspect their documented
scope: source or launcher metadata validation is not a native lifecycle;
offscreen dialogs are not Explorer, physical input, mixed-DPI or UAC proof.

Console and first-render observations should use existing calibrated,
project-specific read-only observers where available. Do not duplicate their
implementation here, infer a universal guarantee from event hooks/samples, or
capture unrelated windows or private session contents. If no reviewed observer
is available, report the dimension not-run or use bounded manual exact
candidate evidence; an unattended calibration is not product proof.

## Native startup and monitor-fit fixtures

The [pure window binding policy and synthetic examples](WINDOW-BINDING.md)
exercise same-process splash replacement before binding, strict retained
window identity afterward, and real-DPI work-area preflight arithmetic. They
never invoke native APIs or qualify a product; use reviewed native evidence
for actual window ownership, resizing, layout and keyboard behavior.

## Scoped lifecycle comparison

For independently reviewed exact installer/portable evidence, use the opt-in
[typed lifecycle intake](LIFECYCLE.md) and its [separate fixed native fixture
plan](NATIVE-LIFECYCLE-PLAN.md). The existing plan/observation interfaces remain
available. The lifecycle comparator checks typed scoped file, registry and
process-chain observations, but never performs the lifecycle itself.

## Exact plan and observation intake

Requires Python 3.10+; operates only on local fixed/optical directories on
Windows. It reads declared files only, never executes them or scans globally.
Paths are flat safe filenames under an explicit existing absolute directory.
Linked/reparse components, remote drives, reserved names, path traversal,
duplicate JSON fields, unknown check dimensions/evidence kinds, duplicate IDs,
unreviewed plan bytes and hash/size mismatches are rejected. Limits: 16
artifacts, 4 GiB aggregate, 256 KiB JSON documents, 64 MiB raw receipt and
256 MiB total raw receipts. Use immutable dedicated folders and read-only
media; the verifier is not an adversarial filesystem sandbox or signer.
The host must be trusted and independent reviewed hashes provided out of band.

Try the **inert example**, in a new directory only:

```powershell
$root = Join-Path $env:TEMP ('wqlab-example-' + [guid]::NewGuid().ToString('N'))
$sha = python .\example.py $root
python .\qualification.py $root --plan-sha256 $sha
python .\qualification.py $root --plan-sha256 $sha --observations observations.json
python -m unittest -v test_qualification
```

In a real case, do not generate the expected review hash from an untrusted
received file; compare against the independently recorded plan digest.

Plan schema 1: exact `candidate {project,commit,tree}`; `artifacts
[{name,size,sha256}]`; `environment {id,descriptor_sha256,tool_pins_sha256}`;
`checks [{id,dimension,definition_sha256,kind,artifact}]`. Check definitions,
environment descriptors and tool-pin hashes bind reviewed external records;
the verifier verifies artifact files and raw receipts, not the external
records unless independently verified by the reviewing workflow. Only the
enumerated dimensions are accepted. Evidence kinds: native, manual,
synthetic, automated, groundcontrol. Physical hotkey and secure-desktop UAC
must be recorded as manual; native-message is not physical. Synthetic
fixtures remain synthetic even if executed on Windows.

Observation index schema 1: `{schema,plan_sha256,observations:[{id,kind,
observation,raw_receipt}]}`. Each pass/fail requires a unique raw receipt file
with exact name, size, SHA; duplicate raw SHA-256 across checks is rejected even if filenames or kinds differ. Skips/not-run use null. One raw source can support
multiple narrowly reviewed derived observations only through separate
independently reviewed per-check receipts referencing that source, or a single combined check, not by copying one declaration
under new names. Omitted checks are emitted as not-run; kinds cannot be
substituted. The known fixed native-smoke receipt cannot be relabeled native
or manual. JSON-named or JSON-looking raw evidence must parse as a bounded UTF-8 JSON object (a valid UTF-8 BOM is accepted); duplicate keys, malformed/truncated input, alternate encodings and invalid recognized fixed-smoke schema are refused, not downgraded to opaque logs. A normalized qualification declaration cannot be its own raw evidence. Plain text logs remain opaque and require independent review of their method and scope. Output is a byte-verified normalized declaration with candidate,
environment, per-check definition/artifact SHA, observation and receipt
reference. The release reviewer checks the raw evidence and its qualifications
independently; no approval or promotion is performed.

## Optional installer observers

The [console and first-visible render observers](observers/README.md) are
separate source-only companion checks for an authorized, disposable ordinary-user
Windows 11 x64 VirtualBox guest. Each measures one narrow signal; neither runs a
product installer or substitutes for the actual lifecycle test. Compile/source
and synthetic filesystem admission checks passed for the sanitized source;
these exact observer bytes still require fresh isolated native positive and
negative calibration before assigning a no-console/no-initial-flash result.
Do not include real desktop data or raw captures in public evidence.

## Fixed synthetic Windows smoke

This is intentionally a **non-product** fixture. It refuses non-Windows 11
x64, elevated/noninteractive sessions, non-VirtualBox machines, a live
network and non-optical source. Mount exact `Native-Smoke.ps1` on a new
read-only guest optical image labelled **WQLAB**; independently review its
SHA-256 and the guest isolation state. The guard alone does not prove a
disposable guest. Do not use a guest with personal data, and do not expose
host folders. The native WinForms fixture has no registered global hotkey
and only sends two test messages to its own verified HWND. It reads its own
accessibility object and actual window DPI, and models file persistence
using non-executable invented data. It creates a fresh dedicated scratch
leaf within the guest ordinary user's LocalAppData and leaves evidence there.

From the isolated ordinary-user guest, in Windows PowerShell 5.1:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File D:\Native-Smoke.ps1 -ExpectedSha256 <reviewed-sha256>
```

Optionally add `-SerialReceipt` **only** when the host has explicitly mapped
guest COM1 to a dedicated evidence file. It sends the exact JSON receipt as
base64 and SHA-256; it does not receive commands. Decode once and confirm the
hash matches, after shutting down the guest. A failed or absent serial receipt
does not prove success. The output classification is `synthetic`, with explicit
nonclaims. It establishes the fixed fixture's own native message handling,
single-window DPI, internal accessibility name and modeled persistence only.
It cannot prove a product installation/upgrade/uninstall, tray, physical
hotkey, mixed-DPI, independent UIA/screen reader, actual UAC, portable or crash
recovery. Those require the actual candidate and reviewed project fixture.

### Validation

The standalone Python unit suite ran 24 tests: 22 passed and two were skipped
because the normal Windows session could not create file symlinks or directory
junctions. A separate focused run of those two tests in a less restricted
ordinary-user session passed the real junction rejection and retained its
synthetic target; the file-symlink test remained skipped. No Windows permission
or setting was changed. This means 23 distinct tests were executed successfully,
with actual file-symlink rejection not requalified in this draft. The inert
example and PowerShell syntax check also passed. The native smoke itself was
not rerun for this source-only draft; its separate historical exact-byte result
is described below.

The fixed synthetic fixture was exercised in an isolated ordinary-user
Windows 11 x64 VirtualBox guest at 96 DPI: four synthetic observations passed,
including exact receipt transfer and independent SHA readback. Historically qualified exact Native-Smoke.ps1 source SHA-256: `f1d1511306504cd2b1fff809b0afc4a5edae2c36f67f2742f422cab3260cf17c` (the subtree attribute preserves its original reviewed bytes). Local
offscreen native two-dialog self-test also passed. No private screenshots,
guest identifiers, raw logs, personal file paths or device-specific evidence
are included here. Use the unit suite for verifier rejection cases and
re-run the native smoke after affected changes.

## Source and license

The qualification verifier, example, test suite and fixed synthetic smoke are
reused from the author's existing Windows qualification utilities, not a new
implementation. The original MIT license and copyright notice are retained in
`LICENSE`. This standalone distribution has no third-party package
requirements for the Python verifier beyond Python 3.10+. No installer,
executable package, private project log, guest configuration, screenshot, or
credential is included. The historical native-smoke result concerns the exact
script bytes named above, not the current host and not any product. Re-run
unit tests and the isolated fixture if affected source changes.

## Fixed synthetic lifecycle recorder (source-only)

See [the fixed case source and verification boundary](fixed-lifecycle/README.md).
The source checks compile only with deliberately invalid approval, and never run installers. Native
EXE, MSI and ZIP qualification remains a separately reviewed guest operation.

## Fixed split-launch own-child control

The [split-launch synthetic fixture](split-launch/README.md) separates launch,
process identity, owner identity and exact receipt confirmation, with negative
controls for early exit, mismatch and receipt collision. It runs only two
invisible self-built benign children and is not real application-restart or
native release evidence.

## Fixed console-job membership diagnostic

The [console-job diagnostic](console-job-diagnostic/README.md) compares
two process creation flags in a fixed, isolated non-media parent and
descendant. It verifies native membership, identifies known console
helpers, and proves exact owned-job teardown. Hosted Server evidence is
not native Windows 11 client, external supervisor or capture qualification.

## Fixed dual-custody synthetic diagnostic (disabled source)

The [fixed dual-custody diagnostic](dual-custody/README.md) independently
checks exact retained job/peer custody, one-use refusal and explicit
stop evidence on a reviewed non-media hosted Windows Server fixture.
Seven individual controls completed; supervisor-loss remains partial.
The overall result is held by design; no desktop, product or capture
qualification follows. Source-only is deliberately disabled, and the
inert workflow proposal is not an active workflow.

## Synthetic same-volume replacement recovery

From the repository root:

```powershell
python -B harnesses/windows/qualification/test_replacement_recovery.py
```

The test creates and cleans up its own temporary directory, accepts no live
paths, and uses three invented byte strings. Expected identity outcomes:

| Live | Staged | Backup | Outcome |
|---|---|---|---|
| old | new | missing or old | Stop; old live unchanged |
| new | missing | old | Hold; postchecks interrupted; separately review rollback |
| missing | new | old | Partial-move hold; retain both; no retry |
| unknown or other combination | any | mismatched or unverified | Hard stop |

The missing-live layout is **synthetically arranged**, modeling the documented
Windows `ERROR_UNABLE_TO_MOVE_REPLACEMENT_2` (1177) case; no native failure
is deliberately induced. See [ReplaceFileW return values](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-replacefilew).
On Windows x64, the real fixed `ReplaceFileW` call replaces a synthetic
file within that same temporary directory, checks live/new/backup identities,
then performs a separately selected synthetic rollback, preserving both
old backup and displaced new bytes. Non-Windows explicitly skips the native
case and runs the seven synthetic cases. Errors fail the test; no automatic
retry or real-world recovery action follows from a classification.

This is a regression witness, not a replacement executor, publisher
authentication, filesystem crash guarantee, production readiness result or
approval receipt. Real deployments require independently verified target
identity, current state and provenance, exclusive coordination, explicit
authorization, preserved backups, postchecks and a reviewed recovery plan.
An identity mismatch must not be resolved by overwriting unknown files.

## Stable adapter observations (synthetic only)

Use the [pure two-snapshot validator](STABLE-ADAPTER-OBSERVATIONS.md)
for an independently pinned adapter identity contract. Run

```powershell
python -B harnesses/windows/qualification/test_stable_adapter_observations.py -v
```

No enumeration, live device data, traffic, or isolation qualification.
