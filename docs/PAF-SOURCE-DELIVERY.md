# PAF source-delivery verifier

This is a read-only byte and relationship verifier for reviewed PAF source delivery. It does not build, extract, install, publish or confer legal clearance. No vendor archive, binary, private project data or key is included.

## Scope and why this is two gates

The Python utility checks exact bytes and explicit reviewed relationships. It
does not parse NSIS internals, extract packages, run any executable, determine
license sufficiency or certify completeness of an independent module
inspector. No guessed GPL exception. A vendor header identifying GPL is
not complete corresponding source. The reviewer must independently establish
what the compiled artifact **actually** distributes, source and build-input
correspondence, license and attribution, then supply the exact reviewed
inventory. Unknown components, unresolved licenses or missing source are
HOLD. Do not create a passing review receipt just because the tool returned 0.

Profiles are explicit:

- installer-only: PortableApps Installer, payload Start directly; no launcher.
- vendor-installer+vendor-launcher: PortableApps Installer and PAL launcher.
- vendor-installer+first-party-launcher: PortableApps Installer and a distinct
  publisher-owned launcher. The custom launcher has exact reviewed first-party
  commit/build-source provenance, not a fictitious PAL license or generator hash.

A covered-module component explicitly identifies reviewed exact source for each
actual distributed plugin/module. No blanket vendor tool-tree copying. Shared
license/source files may be listed identically by multiple components, but
must match the same file, hash, size and role. Each component has nonempty
source, license text, notice/attribution and build input/instructions; the
verifier checks their bytes, not that their text is legally adequate.
Unknown and not-yet-reviewed components cannot be declared as cleared.

## Preflight inputs (all paths absolute local owned ordinary files/directories)

The review plan is JSON schema 1, phase "preflight", preflight_plan_sha256
null, profile, review_id, origins, components, explicit payload_roots (App or reviewed App subdirectories, never App/AppInfo or installer plugin roots), unresolved_components (must be
empty). Each origin includes id, kind ("vendor-raw", "exact-source",
"first-party-source"), version, source_commit (exact Git identity only for
first-party source; otherwise null), path relative to the separate origin
root, bytes and sha256. Actual raw vendor packages remain in local private
origin storage, **never** in Other/Source or a public artifact/cache merely to
satisfy this verifier. The exact installer/launcher raw pins are independently
supplied to the gate. A covered module's origin must identify separately
reviewed exact source, not simply the entire binary vendor tool package.

Each component contains id, role ("vendor-installer", "vendor-launcher",
"first-party-launcher", "covered-module"), origin ID, license expression and
files. A file has path relative to the actual staged Other/Source, kind
("source", "license", "notice", "build-input"), bytes and sha256. Vendor core
license uses the reviewed GPL-2.0-or-later source-delivery path; no exception
toggle. Supplied source files are read-only. Recognized executable/shared-library/object/archive suffixes and PE magic are refused as source even if declared hashes match; this is not a general binary format classifier.
Source-only build inputs are required. A needed unusual generated binary build
input requires a reviewed alternative source mechanism, not a blanket bypass.

Preflight requires actual installer.ini [Source] IncludeInstallerSource=true
and a distinct retained source snapshot matching the whole source roster.
The snapshot and evidence roots must be outside the package tree. Do not
silently follow reparse points, accept hard links, traverse path aliases or
overwrite an existing receipt. The bounded tree verifier checks ordinary
files, case collisions, exact lengths/SHA-256 and file identity before and
after reads; it is not an adversarial same-account filesystem sandbox. Use
an isolated owned workspace with no concurrent mutations. File roster does
not assert empty-directory identity.

Illustrative command (provided with reviewed data, not runnable vendor fixture):

    python tools/portableapps/source-delivery.py --profile vendor-installer+vendor-launcher       --plan <reviewed-preflight.json> --source-root <package/Other/Source>       --snapshot-root <retained-preflight-source> --origin-root <private-inputs>       --installer-config <package/App/AppInfo/installer.ini>       --installer-sha256 <exact reviewed raw hash>       --launcher-sha256 <exact reviewed raw hash>

The emitted receipt explicitly says source-preflight-only, compiled_modules_verified false and release_authorized false. A separately reviewed consumer build wrapper should require these source inputs, refuse unreviewed profiles, write a create-new receipt outside the package, retain branded builder evidence and refuse stale outputs or failed generators. No build wrapper is included here.
The installer-only profile has no launcher; the vendor-launcher profile has the explicit generator. A reviewed PAL-only builder should refuse custom first-party
launcher mode pending a separately reviewed project adapter. A consumer qualification wrapper may use a distinct nonzero exit for an unqualified structural candidate. Do not treat such a result as release success.

## Reviewed extracted vendor tool roster

A verified raw download does not establish that a separately supplied extracted
folder is the same tool. Before any vendor launch, a separately reviewed wrapper should require the independently reviewed extraction receipt and its exact approved SHA-256 for each selected vendor tool.
Each is an independently reviewed receipt with schema 1, role installer or
launcher, exact raw_sha256, review_id, scope `complete-reviewed-raw-extraction`,
and files [{path,bytes,sha256}] describing every actual ordinary extracted file.
The separately approved exact receipt digest must be pinned outside the tool
and package trees. A receipt is a reviewed claim, not cryptographic proof of
independent extraction; actual trusted inert extraction and manual source/module
review remain mandatory. Synthetic fixtures do not complete any real vendor review. Do not fabricate a receipt from an arbitrary extracted folder.

The independent verifier command is read-only and does not run the tool:

    python tools/portableapps/source-delivery.py --verify-tool-tree <owned-extracted-root> --tool-receipt <reviewed-receipt.json> --tool-receipt-sha256 <approved-receipt-sha256> --tool-role installer --raw-sha256 <approved-raw-sha256>

It refuses extra, missing or changed support files and executable bytes, wrong
role/receipt/raw pins, nonordinary files and unknown entries. A consumer wrapper should check the original tree before use, check the launcher again before launch, and check its copied installer before branding and again immediately before launch. For the latter check, pass `--branded-icon` with the explicit source icon and optionally `--branded-banner` with the explicit bitmap. Only those two fixed slots may differ by exact supplied bytes.
The stock bitmap can remain unchanged. This does not hold file handles through
process creation or prevent adversarial same-account replacement. Use isolated
owned local paths without concurrent mutation. On Windows the verifier admits
ordinary fixed-drive roots only (no UNC, mapped drive or device syntax), and
retains full same-API stat checks. Windows path/handle comparisons omit only
cross-API ctime and filename-derived executable permission bits, while retaining
identity, size, mtime, remaining mode bits, link count and attributes. Exact byte
hashes remain required. Source preflight and the extraction receipt are not
release authorization. Final actual inspection and package/native gates remain separate.
## Final independent readback

An authorized inert inspector must produce a complete module evidence tree
for the **exact** generated PAF and applicable nested launcher. The original
actual installer container and any nested launcher executable are bound to
the actual matching file SHA-256. A mere 7-Zip list of visible package members,
code paths, a disassembly guess, or loaded vendor tool roster is not proof
all code-bearing modules are accounted for. If inspection is incomplete,
origin/source correspondence uncertain, or actual modules cannot be
independently inventoried, HOLD. The generic verifier does not provide a
native NSIS extractor or a module-discovery guarantee.

The reviewed final plan has the same schema with phase "final" and
preflight_plan_sha256 set to the retained original preflight plan hash.
Every initial origin, component, exact member and license must survive.
Only explicitly reviewed additional generated source/config/branding members
or newly resolved components may be added. A generated source file must not
silently replace an original source file; preserve both at distinct reviewed
paths. The actual final Other/Source tree is verified against that complete
plan, not assumed from staged input. The earlier preflight plan, source
snapshot and exact receipt are also required.

Final inventory schema 1:

- profile, plan_sha256, package {bytes,sha256}.
- readback: full actual ordinary extracted/readback package file roster,
  each path, bytes, sha256 and role (source-delivery, approved-payload,
  launcher, installer-resource). Source files must exactly match final plan.
- payload_record: {path,bytes,sha256} of independently reviewed pre-package
  application payload roster under origin root, schema 1 files [{path,
  bytes,sha256}] using actual package-relative paths. No unknown payload
  fallback. Payload is separate from installer/launcher source scope; its
  independent product packaging/license gates remain required.
- containers: id, role, path (@package for outer installer or exact root
  launcher member), sha256. Required profile containers must all match.
- modules: path in independent evidence directory (container-id/...),
  bytes, sha256, container ID, reviewed component ID, readback_path (null
  when nested/stub; otherwise exact installer resource member identity).
  Every actual evidence file must map to a reviewed source component,
  every component must have a real mapped module, each container needs
  its core component, and visible code-bearing installer resources must
  correspond to a module. No unmapped modules are silently ignored.
- inspector_receipt: {path,bytes,sha256} of independent reviewed evidence
  record (schema 1, review_id, inspector_id,
  scope=complete-code-bearing-members-and-source-correspondence-reviewed,
  package_sha256, plan_sha256, preflight_plan_sha256,
  preflight_receipt_sha256, readback_sha256, containers_sha256,
  modules_sha256, payload_record_sha256). Roster hashes use UTF-8 canonical
  JSON with sorted keys, compact separators, no ASCII escaping; list order
  is preserved. The independent person/tool must establish actual scope.
  These fields bind that attestation, do not substitute for real inspection.

Final command adds --preflight-plan, --preflight-source-root,
--preflight-receipt, --package, --readback-root, --module-root and
--inventory. The plan and source-root now identify the independently reviewed
final source plan/tree. A pass is explicitly byte-inventory-match,
license_clearance=false, native_qualified=false, release_authorized=false.
Any subsequent release integration must require this exact receipt, actual
independent license/source review, full package gates, and native checks.

## Synthetic checks

harnesses/portableapps/test_source_delivery.py contains invented text-only package/tool fixtures,
no vendor files or protected assets. All three profiles, generated-source
superset vs original-source substitution, unknown modules/source, missing/
changed source/payload, explicit source config, mismatched raw/receipt,
hardlink/optional linked ancestor, path/case collision, compiled binary in
source, profile/container mismatch and no release-authorized claim. Run in local owned synthetic scratch, with TEMP/TMP redirected if needed. On a Windows host without symlink privilege, that linked-parent fixture reports a skip; the remaining synthetic cases must pass without a workaround. Actual vendor input and native tool execution remain unverified.


## Consumer integration

A consumer should pin an independently reviewed revision of this source and the
exact script SHA-256; keep its build wrapper, actual vendor inputs and reviewed
extraction/module inventory private until independently cleared. Do not duplicate
this verifier or treat a self-declared receipt as independent verification.
No vendor executable or archive is needed by the tests.

Synthetic example (all data invented at runtime, no package installation):

    python -B harnesses/portableapps/test_source_delivery.py -v

Exit 0 from the verifier means exact byte-inventory matches only; exit 1 means
HOLD, and normal argument parsing may return 2. Neither a positive synthetic
fixture nor byte match proves legal sufficiency, completeness of a compiled
module inspector, real packaging, Windows installer lifecycle or release readiness.
