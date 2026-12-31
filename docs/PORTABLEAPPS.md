# PortableApps.com Format

> **DEPRECATED (2026-12-08): this page uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.**

For current PAF source-delivery and independently reviewed extracted-tool byte verification, see [PAF source-delivery verifier](PAF-SOURCE-DELIVERY.md). This read-only verifier is separate from the deprecated 3.8 scaffold below and does not build, execute or clear licensing.

`templates/portableapps/` contains a PAF 3.8 package skeleton, launcher INI,
and x64 NSIS example. Tooling in `tools/portableapps/` scaffolds packages,
creates launcher INI files, validates structure, and creates archives/checksums.
The validator and positive/negative fixtures are in `harnesses/portableapps/`
and `fixtures/portableapps/`.

Use `bash tutorials/portableapps/01-paf-scaffold-validate-pack/verify.sh` for
the offline walkthrough. Read `Get-Help` or `--help` before using a mutating
tool. Signing and external packaging utilities are not included; see
`docs/PREREQUISITES.md` and `docs/RESOURCES.md`.
