# Scoped installer and portable lifecycle intake

This opt-in mode extends [the Windows qualification lab](README.md). It
compares a reviewed six-stage lifecycle policy with supplied raw typed
observations. It adds state continuity and process-chain comparison to the
existing independently reviewed plan/artifact intake. It does **not** install,
upgrade, launch, close or uninstall anything, read a live registry, operate
a guest, or infer actual execution from matching receipt hashes.

## Run the original inert example

From the repository root:

```powershell
python -B harnesses/windows/qualification/test_lifecycle.py --example
python -B harnesses/windows/qualification/test_lifecycle.py
python -B harnesses/windows/qualification/test_qualification.py
```

The example writes original data-only fixture files into a temporary folder,
including text files with package/payload suffixes. **They are not executable
or valid installer/archive packages.** The actual qualification CLI compares
all six typed synthetic receipts, then the test harness removes its own
temporary files. The native program/installer is not executed. To inspect a
persistent copy, run `example_lifecycle.py <new-local-directory>`; its JSON
lists the exact CLI arguments for that dedicated example only.

## Review and run

Use an existing absolute local fixed/optical evidence directory with the
usual qualification plan and its separately reviewed SHA-256. Independently
review the lifecycle policy, observation index, and actual raw stage receipt
descriptors. Do not calculate the expected hashes from unexplained received
bytes. The plan's artifacts must include the exact baseline installer,
candidate installer, portable package, and payloads being checked.

```powershell
python -I -B harnesses/windows/qualification/qualification.py D:\Reviewed\Lifecycle `
  --plan-sha256 <reviewed-plan-sha256> `
  --lifecycle-policy lifecycle-policy.json `
  --lifecycle-policy-sha256 <reviewed-policy-sha256> `
  --lifecycle-observations lifecycle-observations.json `
  --lifecycle-observations-sha256 <reviewed-observations-sha256> --json
```

All four lifecycle options are required together. Do not combine this mode
with the legacy `--observations` option. The legacy plan/observation command
and its exit/output semantics remain unchanged; it refuses new lifecycle
receipt types so a scoped finding or synthetic classification cannot be
promoted by passing the receipt through the older generic evidence route.

JSON mode has exactly one bounded deterministic ASCII JSON envelope on
stdout, with schema, ok, counts, stage results and sorted findings on valid
input. Exit 0 means reviewed bytes and scoped typed observations match the
policy, not a native or release pass. Exit 1 means missing/mismatched/stale
reviewed bytes, missing/skipped/failed stages, or differing required
observations. Exit 2 means invocation, unsupported/malformed/unsafe input,
or other I/O/limits. A malformed or unsafe input emits no usable stage data.
The ordinary non-`--json` lifecycle display is formatted JSON. A positive
lifecycle result explicitly states `execution_verified: false`.

## Required sequence and scope

| Stage | Required evidence |
| --- | --- |
| before | No owned installed, installer-state or portable roots, user-state root or owned process; scoped registration absent. |
| installed | Actual clean predecessor installation; exact baseline payload; seed and hash invented user data and settings; scoped owned registration present; start exact predecessor and retain its PID, process creation identity and image identity. |
| upgraded | Actual supported running upgrade; prior exact process exits cleanly, distinct later candidate process observed active with exact candidate payload; data/setting sentinels unchanged; registration remains present; check the scoped engine receipts/journal if applicable. |
| uninstalled | Actual final uninstall; exact prior candidate process exits, no owned replacement; install root and scoped owned registration absent; app-specific installer-state absent unless exact intentional retention documented; intended user data/settings retained, no additional scoped user-state files. |
| portable-old | Actual selected portable ZIP or PAF package, run original location, observe exact payload process and close it; preserve portable-specific data sentinels. |
| portable-relocated | Move only reviewed portable root after close; run exact payload in new location and close it; old path remains absent; portable data preserved. |

The policy states one installer format (MSI or EXE) and one portable format
(PAF or ZIP). A labelled format or hash match is not archive/installer
validation. A native EXE case does not qualify MSI; a native ZIP case does
not qualify PAF. An applicable MSI, PAF, cancel, busy-refusal, rollback,
UAC, scope-change, downgrade or reinstall case requires its own real
reviewed test. This v1 comparator's happy-path matrix is only for an
ordinary-user Windows 11 x64 scope, one supported predecessor, two
distinct payloads, owned processes that exit with code zero, absent install
root after uninstall, and exact intended retained user files. Nonzero
installer/portable action or child process exits, including a pending
reboot code, are findings, not green. Do not force an incompatible product
into this matrix or waive its project-specific checks.

## Version 1 policy and observations

The full, directly runnable specimen is generated by
[example_lifecycle.py](example_lifecycle.py) from
[original data-only inputs](../../../fixtures/testing/installer-lifecycle/synthetic-inputs.json).
The policy has these exact top-level fields:

- `schema: 1`, `plan_sha256`, `fixture_id`, `run_id`,
  `classification` (synthetic or native), `installer_format` (msi or exe),
  `portable_format` (paf or zip), `platform: windows-11-x64`,
  `windows_build` (reported exact numeric build ≥22000), `token: ordinary`.
- `packages`: exact plan artifact filenames under keys `baseline`,
  `candidate`, `portable`, `baseline_payload`, `candidate_payload`,
  `portable_payload`. Package identities are distinct and baseline/
  candidate payload bytes differ. The portable payload may equal the
  candidate payload. Suffixes must match the declared mode.
- `installed_payload_path`, `portable_payload_path`: safe relative image
  path beneath the associated scoped root. `retained_user_files` and
  `portable_data_files`: explicit nonempty lists of relative path, size,
  SHA-256 describing the inventoried original synthetic or authorized
  sentinel files. These identities must remain unchanged.
- `installer_state_retention_reason`: null for an absent app-specific engine
  state root after uninstall, or a bounded plain-text reason for its exact
  intentionally retained file inventory. It cannot change across subsequent
  portable stages.
- `registry_scope`: explicit selected rows `{id,key,value,retention}`.
  Key is a canonical relative-style `HKCU/Software/...` identifier;
  value is the selected value name or `@` for default. Retention is
  `owned-registration`, `retained-user`, or `unchanged`. Raw registry
  contents, whole registry exports and credential-like path/value names
  are prohibited. A retained user value, if selected, must stay present
  and unchanged after install; owned registration must be absent before
  install and after removal.
- `stages`: exactly the ordered six objects `{id,check_id,roots,registry}`,
  referencing distinct check IDs in the byte-verified plan. Plan dimensions
  are clean-install, clean-install, upgrade, uninstall, portable, portable;
  kinds must equal the selected classification, artifact must be the
  corresponding baseline/candidate/portable package. Other plan checks
  are explicitly not assessed by this mode.

Each `roots` object has exactly the five keys `install`,
`installer-state`, `user-state`, `portable-old`, `portable-new`.
Installer-state is the app-specific installer-engine receipt/journal root,
not the whole packager directory. It is absent before installation, can
be expected present or absent during installed/upgraded stages (for
example, absence for a case with no separate MSI metadata root), and is
absent after final uninstall unless an exact intentional retention
inventory and reason were independently reviewed. Any observed
post-uninstall engine-state inventory and digest must then remain unchanged
through both portable stages, including generated metadata observed after
uninstall. Each value is
`{scope_sha256,state,entries}`; state is present, absent, or (observations
only) unobserved. Every role has a distinct, independently reviewed
location digest that must match across all stages. For an actual fixed
Windows fixture, hash the UTF-8 encoding of its reviewed normalized
absolute root string (Windows GetFullPath, trim the trailing separator
except drive root, lowercase invariant, backslash separators); do not
publish the absolute paths. An absent root has no entries. Present roots
have complete scoped entry lists: directory `{path,kind:"dir"}` or file
`{path,kind:"file",size,sha256}`. List parent directories explicitly.
Unexpected files/directories, missing entries, wrong type/size/hash, or
wrong root identity/presence are findings. Only for **installer-state
policy entries**, runtime-generated engine metadata can be declared
`{path,kind:"generated-file",max_bytes,reason}`: an exact JSON filename,
positive bound ≤256 KiB, and explicit reason at each required stage.
This permits an expected file whose raw digest is not knowable before
execution. Its actual observation is still a normal file entry containing
size and SHA-256. The result lists the observed exact digest and reason
with "content not pre-pinned"; independently examine the metadata's
semantic identity and content. No wildcard, arbitrary extension or
generated rule for payloads, user data, or portable files is permitted.
This rule checks existence/path/type/bound, not actual JSON contents or a
pre-known content hash. The normalized representation
can be prepared from reviewed PortableProof folder entries after a
quiescent capture; reject links/exclusions/partial snapshots, account for
a missing root explicitly, and bind the original receipt bytes. Do not
reuse a before snapshot as after evidence. The receipt is not a new
live PortableProof scanner.

Each selected registry observation is
`{id,scope_sha256,state,type,sha256}`. Scope SHA-256 is the UTF-8 ASCII JSON
encoding of `{"key":key,"value":value}` with sorted keys, no whitespace or
newline, using `ensure_ascii=True` and separators comma and colon.
State is present/absent/unobserved; absent or unobserved has null type
and digest. Present values require an explicit supported registry type
and SHA-256 of a canonical JSON object with sorted keys `type` and
`value`, same encoding convention. For the synthetic collector, string
types retain their exact unexpanded string; DWORD/QWORD are unsigned
integers, binary is lowercase hex, multi-string is an ordered list of
strings. Only the type and digest are kept, never raw value data. Review
the collector's encoding and the selected paths separately; the comparator
does not read the registry or establish complete key coverage.

The independently pinned observation index has fields `schema:1`,
`plan_sha256`, `policy_sha256`, `run_id`, and `receipts` (unique
stage rows `{stage,status,receipt}`). Status is observed, failed,
skipped, or not-run. Observed/failed includes unique raw receipt descriptor
`{name,size,sha256}`; skipped/not-run has null. Omitted stage is a finding.
No receipt file or digest may be reused across stages.

Each raw receipt is a bounded object with fields `schema:1`,
`tool:"installer-portable-lifecycle"`, `fixture_id`, `environment_id`,
`windows_build`, `platform`, `token`, `plan_sha256`, `policy_sha256`,
`run_id`, `stage`, `sequence` (1–6), `classification`, `operation`
(inspect/install-baseline/running-upgrade/uninstall/portable-run-close/
portable-relocate-run-close), `package_sha256`, `operation_exit_code`
(null for before, actual numeric code otherwise), `roots`, `registry`,
`processes`. The latter has `started`, `active`, and `exited` lists.
A process is `{pid,creation,role,image,sha256}`, with positive PID and
positive Windows FILETIME creation identity, role install/portable-old/
portable-new, relative image path, and exact image SHA-256. Each exited
entry is `{process,exit_code}`. The comparator checks exact identity,
later creation time for restarted/relocated processes, and expected
start/active/exit counts, not a stale PID or a self-declared success flag.
Obtain process creation identity/path/hash from the actual owned process
and wait on its own handle; do not reuse process names or PID alone.
Before/after observations are supplied evidence, not guaranteed continuous
proof that no unrelated process or write happened in between.

## Trust, limits, and review

All actual input documents and artifact names are flat ordinary local
paths under the one evidence directory. The lifecycle mode additionally
refuses hardlinks, traversal, path aliases, special files, reparse/junction
components and sensitive names. Relative logical snapshot entries cannot
direct the verifier to another filesystem or registry location. Use a
trusted, quiescent evidence folder and independently reviewed out-of-band
hashes; this is not a malicious-filesystem sandbox or a digital signer.
Plan artifacts use the existing 16-artifact/4 GiB aggregate limits;
each policy/index/receipt JSON has a 256 KiB cap, at most six stage
receipts, 512 file/directory entries and 64 registry rows per stage,
eight identities per process list, 32 sentinels per category, and 128 KiB
JSON output. Malformed or oversized evidence is refused, never silently
truncated as success.

Use the existing Windows qualification runbook for the actual native
execution boundary; [the separately reviewed fixed native fixture plan](NATIVE-LIFECYCLE-PLAN.md)
is not execution authority. Independently inspect the actual raw receipt
method, package provenance, process identity, token and guest isolation.
The comparator does not authenticate who generated receipts, cannot
measure runtime residue globally, and cannot prove that a path had no
transient write between captures. Use FieldVerify/ProjectDesk and normal
release evidence for the separate project verdict. Do not use this to
delete anything or promote a partial native result.
