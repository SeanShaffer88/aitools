# Local development starters

Prepare these on Windows 11 x64 before a project needs them. Start with synthetic data and a separate folder. Do not run a starter from an active project.

| Starter | Check | Limit |
| --- | --- | --- |
| [Browser](browser/README.md) | Headless Chromium adds an item, reloads it, and rejects empty input. | Does not test other browsers or a production site. |
| [Godot](godot/README.md) | GUT runs two named checks and produces a JUnit report. A separate run checks that a failure is caught. | Does not test graphics, devices, or exports. |
| [Mock service](services/README.md) | Docker Compose checks four HTTP responses on a temporary loopback port. | Does not test a database or a production service. |
| [Blender](blender/README.md) | Generate a synthetic GLB and check named meshes after re-import. | Does not test rendering, Godot import, or game performance. |

Use the [local AI readiness check](local-ai/README.md) before a terminal AI job.

Set up each dependency first. Versions and hashes are in the individual guides or lock files. Run only the check you need. The `justfile` is optional. Run `just --list` to see the checks. No recipe installs tools, uses a local AI model, or publishes files.
