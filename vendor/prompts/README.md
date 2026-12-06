# vendor/prompts/ — prompt & workflow assets copied from reference repos

Actual files (self-hosted), copied from permissively licensed repos. Each
subfolder keeps the source LICENSE. Use these as agent prompt templates,
system prompts, eval batteries, or orchestrator configs.

| Path | Source | License | Contents |
| --- | --- | --- | --- |
| `vendor/prompts/3dcodeverse/` | gaoypeng/3dcodeverse | Apache-2.0 | text_to_3d / image_to_3d / image_judge system prompts + `batteries/` eval YAMLs (blender, cadquery, threejs, …) |
| `vendor/prompts/cyclopsctl/` | OlaProeis/Cyclopsctl | MIT | handover prompt, Cursor skill (`SKILL.md`), `cyclopsctl.toml.example` orchestrator config |

Related: `vendor/forgestat/` (MIT) holds forgeStat's `.env` example; its CI
workflows were copied to `templates/ci/rust-ci.yml` and `templates/ci/rust-release.yml`.

Reference-only (no license — do NOT copy): OlaProeis/dotfiles-coach,
owebeeone/rust-split. They are indexed in the DevTools info library instead.
