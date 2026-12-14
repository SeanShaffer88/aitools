# Staged Windows release proof

Copy this template into a private release handoff. Fill in the approved
scope. Replace each blank only with an observed result.

## Scope and identity

- Allowed actions:
- Repository and exact source commit:
- Version, workflow, and run ID (include the attempt number):
- Archive and Setup SHA-256:
- Previous installer versions used for the upgrade check:
- Windows edition, build, and architecture:

## Checks

| Check | Result | Evidence or reason |
| --- | --- | --- |
| Source commit and staging receipt agree | Not checked | |
| Downloaded archive and asset hashes agree | Not checked | |
| Clean Setup and installed app launch | Not checked | |
| Upgrade from each listed version, with user settings and files | Not checked | |
| Reinstall after removal | Not checked | |
| Interactive uninstall from Windows Settings | Not checked | |
| Keep-data option is selected by default | Not checked | |
| App and registration are gone; settings and test files are unchanged | Not checked | |
| Release-specific check on the installed build | Not checked | |

## Response rules for the assistant

- Use a disposable test profile or VM and synthetic files. Never use a live
  profile to test removal.
- Record each result as Pass, Fail, Blocked, or Not checked. Do not carry a
  pass from a rehearsal to a Setup with a different SHA-256.
- Report the first blocking result, the tests still open, and a link to the
  run. Keep raw logs, names, and paths out of public notes.
- A staging pass is not publication approval. Do not tag or publish unless
  the user approves that separate action.

## Support scope and other package formats

- Get the supported Windows release and architecture before staging. Verify them on the test system and name them in the report. An unsupported OS is not a release gate. A Windows test does not qualify a different release or architecture.
- For a PortableApps installer, test an upgrade with a file in Data and a separate old file in App. Verify which file stays. Move the complete folder and run its launcher. If a wizard appears during a quiet command, record the interaction instead of reporting unattended success.
- For an MCP bundle, check the manifest and test the extracted server with a real MCP client. List tools and read a synthetic file. A client test does not prove that a separate desktop app can install the bundle.
