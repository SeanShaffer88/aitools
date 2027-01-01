# Offline UI Automation observation reducer
Checks a previously collected, independently pinned Windows UI Automation (UIA) observation against a reviewed plan. It does not launch or invoke a UIA provider, application or browser, send input, request a network action, or certify native behavior. Use synthetic or expressly authorized local evidence only. Keep raw observations private; accessible names can contain sensitive information.

## Usage
Python 3.12 or newer (standard library only). Actual file admission targets Windows 11 x64 and an ordinary local fixed drive. The examples are synthetic and do not represent an actual process or application. From this directory in ordinary PowerShell, get the exact example paths and SHA-256 values, then run:

```powershell
$plan = (Get-Item -LiteralPath '.\example-plan.json').FullName
$snapshot = (Get-Item -LiteralPath '.\example-snapshot.json').FullName
$planSHA = (Get-FileHash -LiteralPath $plan).Hash.ToLowerInvariant()
$snapshotSHA = (Get-FileHash -LiteralPath $snapshot).Hash.ToLowerInvariant()
python -B .\classify_uia.py --plan $plan --plan-sha256 $planSHA --case sample-dialog --snapshot $snapshot --snapshot-sha256 $snapshotSHA --expected-pid 42 --expected-start-utc 2025-01-02T03:04:05.1234567Z
```

For actual evidence, independently record expected plan/snapshot hashes, process ID/start and trusted collection context before reduction. Never replace independent evidence pins with a fresh digest of unknown files simply to get a match. Use reviewed generic case/rule identifiers that contain no personal information. Plan `manual` codes identify remaining human checks; `required` lists bounded name/role/state rules. Output reports only these plan IDs, fixed reasons/counts, focus-observation booleans and fingerprints. It does not echo raw UI names, automation IDs, values, paths, timestamps, PID or exceptions.

Exit 0 means specified observations matched, not a native test pass. Exit 3 means held (missing, invalid, ambiguous or unverified evidence); exit 2 is CLI usage error. `nativeQualification: not-established` is always emitted. The input provider's claimed `Pass` is merely required evidence shape, not a verified verdict. Never use this tool to bypass a held provider, execution policy, or required device/product check.

## Admission and limits
The reducer accepts canonical absolute drive paths, rejects remote/mapped/substituted/device paths, ADS, aliases and reparse ancestors. It verifies root-only drive mapping first, ordinary ancestors top-down and an ordinary single-link leaf before querying the full volume path. It rechecks mapping, ancestors and leaf afterward, before reading and while the file handle remains open. Cross-API identity compares device/file identity/size/modified time/link count; creation/change time compares the same API pairs only. Exact SHA-256, 4 MiB cap, JSON nesting 32, duplicate/nonstandard/malformed JSON denial, parseable exact UTC and 2,000 nodes maximum. Typed state fields and exact visible non-password unique name/role matching are required. Empty/manual-only or partial observations remain held.

Not an atomic hostile-filesystem boundary: Windows path checks can race, no held relative directory traversal, no effective ACL or provider authenticity proof, no network isolation or guarantee against OS probes under hostile concurrent changes. No full native UI/focus order, actual keyboard input, screen-reader, visual, route, process authenticity, or behavior proof. Test those separately in approved native environment.

## Synthetic tests

```powershell
python -B .\test_classify_uia.py
# Optional actual Windows ordinary file/hardlink admission, synthetic TEMP only:
python -B .\test_file_admission_windows.py
```

Pure tests cover shape/status, malformed/deep JSON, UTC, field/node caps, ambiguous/password/offscreen/incorrect observations, path lexical denials, mocked drive/ancestor/leaf/full-volume call ordering and ctime comparison. The optional Windows test uses an explicitly inspected stable ordinary fixed local TEMP parent and create-only unique owned directory, exercises an ordinary file, wrong hash/duplicate JSON, and actual hardlink denial if available. It does not request a remote path, invoke a provider, create a junction/mapped drive, or substitute live paths. It records root and known leaf identities/bytes. Cleanup rechecks the exact ordinary roster and identities, unlinks only individually known verified leaves, and removes only its own empty root. Foreign or uncertain members cause a hold and preservation, not recursive cleanup. This is scoped to stable ordinary synthetic inputs, not an atomic concurrent-filesystem safety guarantee. A skip means the native file check was not exercised; never count it as a pass. Real reparse/drive mapping denial and concurrent replacement require separately scoped synthetic testing; no OS hostile-race claim.

This candidate contains source and synthetic examples/tests only. Independent code review and repository/Windows test evidence are required before release. No private snapshots or provider code should be added. No network action is requested; hostile concurrent path replacement may still cause OS lookups or races.
