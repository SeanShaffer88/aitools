# DockLite 1.0.0 - close-out note

- Date: 2026-12-18
- Repo: https://github.com/SeanShaffer88/DockLite
- Release: https://github.com/SeanShaffer88/DockLite/releases/tag/v1.0.0
- What: Small Docker workbench CLI. Fourth tool in the second small-engines set.
- Commands: ps, images, build, run, stop, rm, logs, info.
- Design: drives the docker binary via subprocess. Python stdlib only at runtime. No prune, no volume removal, force only via rm --force. Tests use a fake docker. Tests passed at the gate.
- Release page has the DockLite-v1.0.0.zip asset.
