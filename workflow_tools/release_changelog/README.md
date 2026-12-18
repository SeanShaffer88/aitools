# Release changelog

Use one entry per release. Include only headings with real changes. Use this order when more than one applies: Added, Changed, Deprecated, Removed, Fixed, Security.

```markdown
## [x.x.x] - YYYY-MM-DD

### Fixed
- Describe the fix.
```

Empty sections in older entries are accepted but omitted from extracted notes.

For new releases use the actual version and the planned UTC release date. For historical entries use the published date when available; do not guess missing dates. Preserve historical text. Do not edit existing GitHub releases or tags just to change formatting.

```sh
python workflow_tools/release_changelog/release_changelog.py 1.2.3 --template --date 2026-12-17 --sections Fixed
python workflow_tools/release_changelog/release_changelog.py 1.2.3 --file CHANGELOG.md --extract release-notes.md
python -m unittest discover -s workflow_tools/release_changelog
```

The checker reads one UTF-8 changelog and stops at the next level-two heading, even if it is a legacy heading. It requires one exact numeric version/date heading, one or more standard sections in their original order, and at least one real bullet. It writes notes only to a new output path if requested. Run it before packaging, uploading, or tagging when practical. For an existing tag-triggered job, extract and validate before publishing. Supply the version from the checked tag, not from branch text.

This is format and extraction evidence only. It does not classify changes, check that notes are factually complete, build artifacts, sign installers, create tags, or publish anything. Repositories with unusual version formats, forks, and source-only repos may need a separate rollout review.
## Package release adoption

The PixBatch, SvgForge, WaveScrub, and ReportForge 1.0.1 workflows use this checker. A pull request builds and tests a package without creating a release. A version tag checks that the package version matches the tag, builds the package again, and creates a draft. Verify the draft files before publication.

Consumer workflows pin the checker revision and its SHA-256 digest. Update both pins together. This checker alone does not verify package metadata or uploaded file hashes. The package workflow must do those checks separately.
