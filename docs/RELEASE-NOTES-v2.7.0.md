# aitools v2.7.0

## Highlights

- Adds a preflight to the Linux and Windows repository runners. It reports the
  required tool versions and all missing prerequisites before tests begin.
- Adds reviewed platform, requirement, write-boundary, and test-evidence notes
  for the core build and release helpers.
- Runs the same cross-repository checks on `main` and `v*` tags, so a release
  tag is validated from a fresh CI checkout before the GitHub release is
  published.
- Makes Godot export dry-runs avoid importing projects or creating output
  directories; adds regression coverage for the no-write behavior.
- Includes the recent local Toolbox readiness and read-only discovery resources
  delivered since v2.6.2.

This is a source release. It does not attach application installers or certify
that a consuming project's own build, signing, device, or publication checks
have passed. Use the Git tag or GitHub-generated source archive for this exact
repository revision; run the consuming project's required checks separately.
