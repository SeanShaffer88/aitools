# GitBench 1.0.0 - close-out note

- Date: 2026-12-18
- Repo: https://github.com/SeanShaffer88/GitBench
- Release: https://github.com/SeanShaffer88/GitBench/releases/tag/v1.0.0
- What: CLI-first Git workbench. Second tool in the second small-engines set.
- Commands: scan, status, stage, commit, branch, diff, log, sync, conflicts.
- Design: state from git status --porcelain=v2 --branch. Sync is fast-forward only. No reset --hard, no clean, no force push.
- Stack: Python, stdlib only at runtime. Tests run at the gate and passed.
- Release page has the GitBench-v1.0.0.zip asset.
