# DiskMount 1.0.0 - close-out note

- Date: 2026-12-18
- Repo: https://github.com/SeanShaffer88/DiskMount
- Release: https://github.com/SeanShaffer88/DiskMount/releases/tag/v1.0.0
- What: Small virtual-disk image manager CLI. Seventh and last tool in the second small-engines set.
- Commands: create, list, script, remove, info.
- Design: creates raw and fixed VHD image files in one store dir, keeps a JSON registry, writes ImDisk / losetup / hdiutil mount scripts. Never mounts anything itself. Python stdlib only at runtime. Tests passed at the gate.
- Release page has the DiskMount-v1.0.0.zip asset.
- The second small-engines set is now complete: DroidForge, GitBench, OcrBatch, DockLite, ModelShed, MakeForge, DiskMount. PackSmith was skipped by the user (AppWrap covers installers).
