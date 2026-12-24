# Fixed synthetic Windows lifecycle recorder

This is source for **one fixed original synthetic lifecycle case**, not a
general installer runner. The paired EXE, MSI and ZIP fixtures are original
programs. Their exact reviewed source is in [fixture-source](fixture-source/),
and staged artifact/source digests are in
[the pin inventory](../../../../fixtures/testing/fixed-lifecycle-recorder/pins.json).
No installer, recorder binary, private signing key or real account approval is
distributed here.

## Admission and scope

Never launch the recorder on the host or an ordinary production desktop. Use
an owner-approved existing disposable offline Windows 11 x64 guest with a
verified ordinary interactive account, exact SID, profile-path digest,
Windows build, optical media identity, and recovery snapshot. Disable shared
folders, clipboard, file transfer, drag/drop and network as agreed in separate
guest review. Do not change a guest policy, credential or privilege to make
this case run. A filtered administrator token is not an ordinary token.

Build one x64 .NET Framework WinForms executable from
FixedLifecycleRecorder.cs, FixtureRecorderNative.cs, MsiFixtureRegistration.cs,
FixtureOwnedProcessIdentity.cs and FixtureReceiptData.cs using the reviewed
Framework64 compiler and an independently reviewed embedded resource named
FixedLifecycleApproval.json. Its exact JSON contains schema (1), case (EXE or
MSI), run_id, approved_sid, profile_sha256, windows_build, plan_sha256 and
policy_sha256. These actual values and the built executable are private to
the approved case. Compile-only tests use an explicitly invalid schema with
no actual approval or account identity. They never launch the resulting file.
The native helper is compiled into the same executable and only observes
ordinary token/group and regular single-link file information.

The carrier is a read-only optical disc labeled WQLIFECYCLE containing the
exact reviewed executable, independently prepared plan.json and
lifecycle-policy.json, and only the selected case's five pinned artifacts.
EXE uses the exact 64-byte synthetic public trust key; never include its
private key. Independently verify the exact final recorder executable digest
before launching in the guest through normal Explorer. No arguments or paths
may be typed into the recorder. The one-shot visible button runs only the
approved case; without all admission checks it refuses before any write.
If normal execution or access is blocked, stop; never bypass restrictions.

Use [the lifecycle contract](../LIFECYCLE.md) and
[the native case plan](../NATIVE-LIFECYCLE-PLAN.md). The independent policy
must include every required file/registry expectation and five scope
digests; do not derive expected policy from actual observations. Unknown
generated metadata is only permitted at exact separately reviewed
installer-state JSON paths with explicit reason and size cap; review that
metadata separately. Its observed hash is not its expected hash.

## Real actions and evidence

- Preflight verifies immutable artifact bytes, identities and clean named
  roots, and refuses ambiguous same-name running processes.
- The EXE fixture installs baseline using the pinned AppWrap CLI user scope
  and synthetic public key. It launches baseline normally and observes the
  exact visible fixture process. Running upgrade uses the documented
  --silent-update option, not --no-launch on that step. All three operations
  use the fixed case receipt log via the global --log option documented by
  pinned AppWrap CLI.
- The MSI fixture uses the fixed WiX per-user MSI, normal Windows Installer
  /i, /qn, /norestart and scoped logging. The predecessor must actually
  remain running at least 65 seconds, beyond the documented Restart Manager
  application-restart eligibility interval. It must exit and the actual
  replacement must appear without a manual launch. Exact old/new
  ProductCode registration observations use the documented MsiGetProductInfoExW
  API, not an assumed Uninstall registry row. All three properties (State,
  VersionString, AssignmentType) for each fixed GUID and current-user unmanaged
  (2), managed (1) and machine (4) context are recorded separately after
  admission. Expected products must report installed state 5, exact version,
  and per-user assignment 0 in context 2; all other rows must return 1605 for
  every property. Advertised products, unexpected errors or mismatches stop
  the case. Admission performs the same read-only check before any writes.
  The app-specific version registry observation is still required independently.
- Both cases observe actual predecessor exit, distinct replacement PID plus
  creation time and known image bytes. A directly started process retains the
original Process.Start object. An automatically restarted app is observed
without relaunch. Its query-limited + synchronize native handle binds exact path, expected
ordinary-user SID and creation time; exit is confirmed by the same held process
  object becoming signaled within 20 seconds, its unchanged creation and actual
  exit time, and its exact unsigned native exit code (including 259 as a real
  nonzero code after termination). No PID reopen or managed exit-code inference.
  The recorder waits at most 20 seconds
for the exact state-verified window. Missing window or empty startup title
alone are readiness conditions; identity mismatch, access error or unexpected
nonempty title remains a hard failure. The replacement must remain running
  until final uninstall. No forced termination or fabricated restart.
- Final uninstall observes actual absence of owned install/registration and
  independently expected installer-state paths, and retained synthetic
  document/settings. ZIP extraction uses the six exact known member hashes;
  the recorder launches the fixed portable app, closes its owned window,
  relocates the directory and launches/closes again, observing the old path
  not recreated. No PAF/native product claim.

Each stage writes the comparator's actual typed receipt before comparing
against independent policy. A discrepancy stops subsequent execution.
Scope enumeration is limited to the five fixed product roots, 512 entries
and 128 MiB per stage (64 MiB per file), with reparse/hardlink and
private-name rejection. No raw registry contents are emitted; selected
version/type hashes are recorded. The separate synthetic Owner.txt marker
belongs to the recorder outside those five product roots. Retain it and the
recorder receipts separately for review; they are not app residue. This
cannot establish global absence of files or registry changes.

The recorder keeps bounded redirected stdout/stderr, operation-native
MSI/AppWrap logs with 8 MiB observed ceilings, individual actual exit proofs,
stage receipts, registration evidence, and a SHA-256-indexed partial or
complete observation set beneath its new fixed local receipt directory.
Failures report bounded checkpoint names, exception type, HResult and numeric
Win32 error (if applicable), not arbitrary messages or absolute paths. The
last 256 checkpoint labels are retained for the failed stage and dropped
count disclosed. The independent index still identifies only actual receipts.
A timeout or capture overflow stops the recorder without force-killing
even the owned process. Native logs may continue growing after a timeout;
preserve the guest and actual evidence for independent recovery. No retry
into a dirty case. Nothing is transferred or copied out automatically, and
no cleanup/restore occurs in this source. Native log content and receipt
bytes require independent review before export or comparator evaluation.
Classification remains synthetic; the public comparator does not certify
execution.

## Source, compiler and inert-child checks

From the repository root:

    python -B harnesses/windows/qualification/fixed-lifecycle/test_fixed_lifecycle_source.py
    python -B harnesses/windows/qualification/test_lifecycle.py
    python -B harnesses/windows/qualification/test_qualification.py

The first checks pinned source bytes, guard/order invariants, and compilation
on Windows with deliberately invalid approval data, plus 20 data-only
classifier scenarios in an isolated test executable linked only to the pure
classifier, and 11 synthetic data checks through the same read-only inventory,
policy matching and serializer (ordinary nonempty nested tree, exact hashes,
mismatch, long timestamp roundtrip, bounds). These data test executables do not
link the recorder or process-identity adapter. A separately compiled native
identity test links only the exact held-handle helper and a fixed self-child
which returns 0, 17 or 259; it refuses a running-child exit observation, checks
actual signaled exit and creation time, compares the direct child's exit code,
and reports whether the legacy enumerated managed Process path failed. No
caller-selected program or actual fixture is executed. The latter two test inert
data intake and compatibility. None executes the recorder or fixture,
installs a package, exercises Restart Manager, or qualifies a native guest.
Native EXE, MSI and ZIP observations remain separately required. The exact
R4 recorder was independently observed in an ordinary-account disposable
offline Windows 11 x64 guest for the fixed MSI and associated ZIP lifecycle:
six scoped stages passed. EXE was not run for this R4 checkpoint and remains
unqualified; skipping that fixture does not waive any product or release
requirement. The static pin inventory is not native execution proof. No
actual private receipts, account identity, guest data or packages are
published with source. No product/UAC/rollback or other-format qualification
is implied.

Microsoft's documented [WaitForSingleObject](https://learn.microsoft.com/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject),
[GetProcessTimes](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes),
and [GetExitCodeProcess](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodeprocess)
semantics keep termination and actual exit status separate.

Microsoft's documented [MsiGetProductInfoExW](https://learn.microsoft.com/windows/win32/api/msi/nf-msi-msigetproductinfoexw) semantics and Restart Manager API eligibility:
[RegisterApplicationRestart](https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-registerapplicationrestart).
AppWrap source is pinned to its reviewed 1.16.4 revision
[9d4df545](https://github.com/SeanShaffer88/AppWrap/tree/9d4df545).
