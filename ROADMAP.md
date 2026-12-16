# Roadmap

## Available now

This toolbox contains runnable tools, starter projects, and test fixtures. The
release update checker has online and offline examples and reports unavailable
or incomparable sources as unknown. The STE drafting aid has a synthetic input
and rules example, with human review kept explicit.

## Completed maintenance priorities

- The Linux and Windows local runners include the platform-specific gates used
  by `.github/workflows/ci.yml`; CI invokes the runners rather than maintaining
  a second list of test commands.
- The catalog validator checks tool-manifest and resource-inventory freshness,
  domain paths, and Markdown links. Run it through the repository suite after
  changing indexed resources.
- The primary CI workflow declares read-only repository contents permission
  and pins its GitHub Actions to immutable commit SHAs with version comments.

## Next priorities

- Keep platform-specific checks in the local runners when adding CI gates, and
  preserve Windows-only checks in the Windows runner.
- Review pinned action revisions as part of routine workflow maintenance; update
  each SHA and its version comment together after reviewing upstream changes.
- Add new roadmap work only for a demonstrated user task or a repeatable gap.
  Keep reference articles in DevTools rather than duplicating them here.
