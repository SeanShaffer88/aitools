# Publishing and release artifacts

## Release preparation

Use `docs/RELEASING.md` for Godot/Android build steps and the project-specific
release workflow. `tools/publishing/gen-changelog.(ps1|sh)` creates a changelog
from Git history. `tools/publishing/verify-release-bundle.(ps1|sh)` verifies ZIP
SHA-256 sidecars and rejects likely secret files inside archives.

```bash
bash tools/publishing/gen-changelog.sh --since v1.0.0
bash tools/publishing/verify-release-bundle.sh --dir ./dist
```

## Release this repository

This is separate from packaging an application built with the toolbox. Prepare a
SemVer tag on the reviewed `main` commit; the `aitools CI` workflow runs both
platform suites on each `v*` tag, using a clean checkout of that exact commit.
Wait for both Linux and Windows jobs to pass before publishing the GitHub
release. The GitHub-generated source archives then identify the tested tag,
not a moving branch. This repository release has no attached application
installers.

For example, after choosing and reviewing the next version:

```bash
git status --short
git tag -a v2.7.0 -m "aitools v2.7.0"
git push origin v2.7.0
# Wait for both tag-triggered aitools CI jobs to pass.
gh release create v2.7.0 --title "aitools v2.7.0" --notes-file docs/RELEASE-NOTES-v2.7.0.md
```

Use the release-specific notes file for the chosen version. If a tag check
fails, do not publish the release. Fix the issue on a new commit and use a new
candidate/version tag; never move or reuse a tag.

## Check for a stable update

Run this check on demand from a **Check for updates** action, local AI tool,
or release smoke test. It compares the installed version to the release
GitHub currently identifies as latest, not to the highest tag in the repo.
It never downloads an installer, starts an updater, polls, or stores data.

```text
python tools/publishing/check-update.py --installed 1.9.0 --repo OWNER/REPO --json
python tools/publishing/check-update.py --installed 1.9.0 --release-json fixtures/publishing/latest-stable.json --json
```

- Use the normal three-part [SemVer](https://semver.org/) form with an optional
  leading `v`. Pre-release identifiers affect precedence; build labels do not.
  A draft, a pre-release, or a tag in another version format is not accepted
  as the latest stable version.
- Only `--repo` makes a request: one read of [public GitHub release metadata](https://docs.github.com/en/rest/releases/releases#get-the-latest-release),
  with no credentials. Supply the current repository name; redirects and
  URLs in the response are not followed. The file mode reads one saved
  release object offline and does not establish that its data is fresh.
- JSON `status` is `update_available`, `up_to_date`, `installed_newer`, or `unknown`.
  Exit `0` means the comparison completed, even when an update exists;
  `1` means the check could not decide, and `2` means invalid arguments.
  A timeout, rate limit, missing release, or invalid response is **unknown**,
  not “up to date.” `release_url` is a GitHub page link in live mode, not an
  asset URL or a signature.

Keep network permission in the calling app. Treat any later download,
artifact validation and installation as separate, explicit steps. Reproduce
the compare and failure paths without internet using
[the offline test harness](../harnesses/publishing/test_update_check.py).

## Upload integrations

- `tools/publishing/steam-upload.ps1` wraps steamcmd; keep credentials outside the repo.
- `tools/publishing/itch-upload.sh` wraps butler; keep credentials outside the repo.
- Required external binaries and setup are documented in `docs/RESOURCES.md`.

Always inspect the target path and run dry-run/WhatIf when the tool supports it.
Never place account credentials or signing material in source, logs, or release
archives. Use `docs/SECURITY.md` for the secrets policy.
