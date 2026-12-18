# ModelShed 1.0.0 - close-out note

- Date: 2026-12-18
- Repo: https://github.com/SeanShaffer88/ModelShed
- Release: https://github.com/SeanShaffer88/ModelShed/releases/tag/v1.0.0
- What: Small local-model workbench CLI. Fifth tool in the second small-engines set.
- Commands: list, pull, run, show, rm, add, info.
- Design: drives the ollama binary via subprocess. Manages .gguf files in a models dir. Python stdlib only at runtime. Tests use a fake ollama. Tests passed at the gate.
- Release page has the ModelShed-v1.0.0.zip asset.
