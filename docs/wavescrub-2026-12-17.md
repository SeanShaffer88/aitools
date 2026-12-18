# WaveScrub 1.0.0 — close-out note (2026-12-17)

New project: WaveScrub, a small, fast, CLI-first audio cleanup engine. It is a purpose-built slice of the Audacity cleanup workflow: trim (time or silence), normalize (peak or RMS, linked gain), fades, a basic noise gate, silence removal, WAV/FLAC/OGG convert with resampling, info, and JSON batch jobs. Python 3, numpy and soundfile only.

- Repo: https://github.com/SeanShaffer88/WaveScrub
- Release: v1.0.0, with WaveScrub-v1.0.0.zip on the release page.
- Tests: pytest suite green before publish.
- CHANGELOG.md follows the standard template. Release workflow takes notes from CHANGELOG.md on `v*` tags and publishes a release with a zip.
- Publish path: repo by the GitHub web route, code files through the connector one by one, workflow files, topics, and release by the web route.
- WaveScrub is project 3 of 4 in the small-engines set. Done before it: PixBatch, SvgForge. Last: a report engine (LibreOffice slice).
