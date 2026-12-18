# PixBatch 1.0.0 — close-out note (2026-12-17)

New project: PixBatch, a small, fast, CLI-first batch image engine. It is a purpose-built slice of the GIMP batch workflow: resize, crop, convert, watermark, thumbnails, and JSON batch jobs. Python 3, Pillow only.

- Repo: https://github.com/SeanShaffer88/PixBatch
- Release: v1.0.0, with PixBatch-v1.0.0.zip on the release page.
- Tests: pytest suite green before publish.
- CHANGELOG.md follows the standard template: `## [x.x.x] - YYYY-MM-DD` with Added, Changed, Deprecated, Removed, Fixed, Security sections.
- Release workflow: on `v*` tags, builds the package, takes notes from CHANGELOG.md, and publishes a release with a zip.
- Publish path notes: the GitHub app cannot create repos, cannot bulk-push to a new repo, and cannot write workflow files. Repo creation and workflow files went by the GitHub web route; code files went file by file through the connector.
- PixBatch is project 1 of 4 in the small-engines set. Next: an SVG engine (Inkscape slice), then an audio cleanup engine (Audacity slice), then a report engine (LibreOffice slice).
