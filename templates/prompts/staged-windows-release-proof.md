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

## Keep distinct lifecycle outcomes

- Before upgrade, set a few non-default preferences and create synthetic user files. Check the values after upgrade. If the installer rewrites the settings format without changing the values, record the new file hash. Use that hash to check that keep-data uninstall leaves the settings file unchanged.
- Record application removal, registration removal, user data preservation, and uninstaller cleanup separately. Check for a leftover owned uninstaller immediately and after a normal restart. Do not delete it by hand or treat a registry check as full cleanup.
- If an installer refuses a retained folder it no longer owns, record the refusal. Use a clean test fixture for the next upgrade. Do not force installation over preserved user data.
- Check documented exit codes for negative tests, such as a missing file or optional dependency. Verify the error and that the program did not write or change files when it should not.

## Change the installer format

- Test the exact old public installer and the exact new staged installer.
  If the new installer must refuse the old format, test that refusal.
  Verify that it does not change the old installation or user data.
- Follow the documented change procedure. If it tells the user to do a
  manual removal first, test that procedure through Windows Settings.
  Check user files, settings, and the new app. Report this as a manual
  change, not as an in-place upgrade.
- When the app changes a Windows setting, start with a known test value.
  If removal must restore that value, check it after removal. A clean
  exit that restores the value first is a separate test.

## Publish the packages that passed

- Include the source commit, run attempt, archive hash, and file hashes
  in the proof. Keep the source commit that built the packages separate
  from later commits merged into the default branch.
- Inspect what the tag would trigger. Do not start a second build to
  publish files that must match the tests. Use the approved promotion
  workflow to upload the tested files to a draft and verify the uploads.
- Check that the release tag points to the source commit that built the
  packages. After publication, download the public files and compare
  their hashes. Check that the stable or prerelease label is correct.
- If a check fails, stop. Report what differs. Do not replace a public
  file or move a tag to make the proof agree.
