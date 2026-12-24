# Fixed native lifecycle fixture plan (not yet executed)

This plan specifies the proposed next qualification for the lifecycle
comparator. It is not a generic installer launcher and grants no permission
to build packages, modify a host or guest, or start an existing VM. Data-only
tests of the adapter remain separate from this native fixture.

## Candidate and input review

Use a new, tiny original WinForms fixture (two distinct compiled executables)
that does not access the network, collect data, start another program, touch
system settings, or require elevation. It shows a clearly synthetic window
and version label. The installed mode uses a dedicated separate synthetic
user-state directory, with a deterministic document/settings sentinel and
a documented close path. The portable mode uses only its dedicated Data
directory and is identified by a fixed marker bundled with the portable
payload, not by guessing host installation state. It closes normally
without writing to the source package or outside the dedicated scope.
No real application files, credentials, settings or personal data.

Prepare a fixed reviewed named pair with the already qualified AppWrap
packager and exact independently verified runtime, not a made-up
"installer" wrapper. A predecessor and candidate must use the same
synthetic project identity, per-user scope, a unique fixed install leaf
and distinct v1/v2 payload bytes. Use an explicit isolated disposable
synthetic signing identity only if the packager requires it. Keep private
key material out of the carrier, fixtures, logs and repository; never
touch production signing keys or enroll user trust. Verify each package
with the reviewed AppWrap verification path, exact build receipt, package
SHA, extracted payload identity and publisher trust limitation. Do not
execute unsigned packages if Windows blocks them, and do not bypass
warnings, UAC, SmartScreen or guest execution policy.

Primary native matrix: **AppWrap EXE predecessor/candidate + actual portable
ZIP** built from the verified candidate payload, including a fixed portable
mode marker and Data. Record the actual known engine, version, package/
payload SHA-256 and source revision. Document each exact command/argument
and timeout before transport. The ZIP must be a real archive; verify every
entry against its explicit path inventory, reject traversal, links,
foreign entries and unexpected bytes, and only extract into the reviewed
disposable guest path. Neither host packaging nor static archive
inspection is runtime qualification.

If the reviewed packager can produce a real per-user MSI pair with a
supported running upgrade and uninstall contract, qualify that as a
**separate** named case with independent package/payload/plan/policy/receipt
hashes (and independent install identity). MSI built for a different
product, the earlier upgrade-only test, or a scripted EXE lifecycle is
not equivalent. If the MSI pair is unsupported, state Not Run and exactly
why. PAF, supervised actual UAC, failure/cancellation and other matrix
extensions are independent checks, not inferred from EXE or ZIP.

## Isolation and execution plan

Use only the owner's currently approved existing disposable Windows 11 x64
guest and exact approved Snapshot 2. Verify current VM ID/name and exact
snapshot metadata, host resource admission, no other active guest/lane,
network disabled, no shared folders, clipboard, drag/drop, USB or host
storage exposure; do not create clones or delete snapshots. Preserve the
owner's other snapshots and state. Root review current guest metadata,
restoration safety and headroom before any boot/configuration/restore.
Mount only the reviewed named fixture, exact package/payload bytes and
guarded fixed recorder on new read-only optical media. The recorder must
verify its own and input hashes and optical/guest/platform/token/network
conditions before acting. No arbitrary path/command input, shell replay,
host registry modification, system/service/security changes or automatic
escalation. Use ordinary user token; abort at unexpected consent/security
prompt, unrelated process, path, state, package result or owner mismatch.

At each stage, verify the exact dedicated location and process image by
absolute local path, image SHA-256, PID and creation time; attach only to
that owned instance and retain its process handle. Do not terminate by name.
Capture the exact raw operation result, owned process start and exit events,
and wait for the expected exit (bounded timeout). No forced close or
arbitrary cleanup. Snapshot only the reviewed install, app-specific installer-state receipt/
journal root, separate synthetic user-state, old portable and new portable roots, and only the selected
synthetic HKCU registration/settings/canary keys/values. Capture at
quiescent points with no background writer; preserve scope, type and hash,
not raw user data. An unexpected file or registration remains evidence,
not a cleanup instruction.

1. Before: check all dedicated roots absent, no owned app, and exact selected
   registration/state absent except declared unchanged synthetic canary.
2. Install the actual predecessor package; verify installed path, exact
   predecessor payload/registration, intended shortcut/startup choices
   (record as separate if not in the declared scope). Seed and hash the
   invented user document/settings, start the exact predecessor and
   record PID/creation/image identity.
3. With that known process running, invoke the exact supported candidate
   upgrade. Verify upgrade exit code, the original process exit and
   newly restored candidate instance, exact distinct v2 payload, unchanged
   state sentinel bytes and expected registration. Do not infer restart
   from process name or file presence. Record candidate state.
4. Invoke the actual documented uninstall of that installed candidate;
   observe exact candidate process exit, no replacement, removal of the
   owned installation and scoped owned registration, app-specific
   installer-state root absent or precisely documented intended retention,
   precise intentionally retained user-state entries and selected
   retained/canary digests.
5. Extract actual portable ZIP into reviewed old location, run exact
   candidate payload, seed/check portable data (separate from installed
   user state), observe owned process and close it. Capture the complete
   old-root inventory.
6. Move only the closed portable root to the separately reviewed new
   location, verify original path absent, start the actual payload in new
   location and observe distinct creation identity, close it, then capture
   the new inventory and prove the scoped old location was not recreated.
   Check the selected registration and installed-state sentinels have not
   changed during portable actions.

Generate typed per-stage receipts from observations, not expected policy
values. For engine receipt/journal files with runtime-generated bytes,
pre-review exact file names/size ceilings and reason for each stage; obtain
their actual raw SHA-256 and examine semantic version/product identity
independently. Do not construct expected digests from the result. Keep canonical scope identities and exact package/payload
provenance outside the guest receipt. Hash closed raw receipts, optionally
send only reviewed bounded synthetic receipt bytes on the separately
authorized evidence-only serial channel, and independently verify exact
readback. Review method and failures before using the lifecycle intake.
End the run by closing owned fixture processes, orderly guest shutdown,
detaching any temporary optical/serial carrier and restoring only the
explicitly authorized known baseline; verify resource slot released and
do not modify other snapshots. Save exact native test limits and
classification: this is native execution of a fixed synthetic fixture,
not native qualification of all applications or installer formats.

No native test has been performed by creating this plan.
