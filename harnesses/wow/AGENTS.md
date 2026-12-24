# Scoped instructions

Read the [root instructions](../../AGENTS.md) as well. Examples below are from the repository root.

## WoW declared-profile audit (offline, read-only)

    python -I -B harnesses/wow/toc_validator.py --audit --root fixtures/wow/audit/addon --toc AuditDemo.toc --profile-root fixtures/wow/audit/profile --profile profile.json --schema schema.json --inventory --json

See [the audit contract and synthetic examples](../../docs/WOW-ADDONS.md).
Use separately sourced client/build/interface and Lua evidence (the example
is not a real client). Exit 0 scoped pass, 1 findings, 2 input/parse/I/O.
No target Lua or SavedVariables execution; syntax/lint and real client gates
are separate and never waived.
