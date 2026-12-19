# DebloatForge 1.0.0 - close-out note (2026-12-19)

- New public repo: https://github.com/SeanShaffer88/DebloatForge
- Built from the user's own repos plus the Cleanup-Debloat star list (83 repos): bloatware removal, Edge tweaks, service and scheduled-task tweaks, cleanup tweaks came from that list.
- 50 tweaks in catalog.json. Each tweak has apply and undo PowerShell.
- Profiles: light 28, game 30, work 31, max 50.
- Safety: plan is a dry run. Apply needs --yes, runs on Windows only, writes an undo log first, and creates a restore point by default.
- CLI commands: list, profiles, plan, apply, report, export, undo. Tkinter desktop UI uses the same core.
- Tests: 7/7 pass at the gate.
- Release: v1.0.0 with DebloatForge-v1.0.0.zip on the release page.
