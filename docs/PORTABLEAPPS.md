# PortableApps.com Format

`templates/portableapps/` contains a PAF 3.8 package skeleton, launcher INI,
and x64 NSIS example. Tooling in `tools/portableapps/` scaffolds packages,
creates launcher INI files, validates structure, and creates archives/checksums.
The validator and positive/negative fixtures are in `harnesses/portableapps/`
and `fixtures/portableapps/`.

Use `bash tutorials/portableapps/01-paf-scaffold-validate-pack/verify.sh` for
the offline walkthrough. Read `Get-Help` or `--help` before using a mutating
tool. Signing and external packaging utilities are not included; see
`docs/PREREQUISITES.md` and `docs/RESOURCES.md`.
