# Scoped instructions

Read the [root instructions](../../AGENTS.md) as well. Examples below are from the repository root.

## Gamegate (local, read-only)

Run the actual CLI for static Godot scene checks, a synthetic combat-policy
fixture, or staged artifact integrity. These checks do not replace Godot
runtime or release qualification. See [the contract](../../docs/GAMEGATE.md).

```powershell
python -B tools/godot/gamegate.py check-scenes --root fixtures/godot/gamegate/project --json
python -B tools/godot/gamegate.py sim-combat --root fixtures/godot/gamegate --fixture combat.json --json
python -B tools/godot/gamegate.py verify-build --root fixtures/godot/gamegate --manifest manifest.json --json
```

Exit 0 = pass, 1 = findings, 2 = invocation/input/I/O error. Inspect the
single JSON envelope and exit code. No network requests or prompts.
