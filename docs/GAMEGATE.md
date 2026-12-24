# Gamegate

Gamegate is a non-interactive Python 3.12+ CLI for three narrow, repeatable
game-development checks. It is self-contained, reads local files only, does
not execute Godot, project scripts, build artifacts, subprocesses or network
requests, and makes no changes to the supplied input tree. It is not a game
engine, installer verifier, or replacement for required native qualification.

## Invocation

From the repository root (use the Python 3.12+ interpreter installed locally):

```powershell
python -B tools/godot/gamegate.py check-scenes --root fixtures/godot/gamegate/project --json
python -B tools/godot/gamegate.py sim-combat --root fixtures/godot/gamegate --fixture combat.json --json
python -B tools/godot/gamegate.py verify-build --root fixtures/godot/gamegate --manifest manifest.json --json
python -B harnesses/godot/test_gamegate.py
```

The examples are original synthetic fixtures; no external dependencies,
private game data, network or Godot runtime are needed. Use an absolute or
relative local directory for --root, and portable forward-slash paths relative
to that root for --fixture and --manifest. Omit --json for a short human
report. Use --help for the command list and each subcommand's arguments.
The CLI accepts --json before or after the subcommand.

## Automation contract

| Exit | status | Meaning |
|---:|---|---|
| 0 | pass | All checks in the selected scope passed |
| 1 | fail | One or more semantic findings |
| 2 | error | Invalid invocation, malformed input, limits, or I/O error |

With --json, stdout contains exactly one JSON object and a newline, with no
progress text or diagnostic stderr. It contains status, counts (integer
counters, including findings), and findings (a deterministic sorted array).
Each finding has file (root-relative or "."), line (1-based integer or null),
node (local node path or null), code, and message. Invalid paths are not echoed.
No timestamp, random seed, absolute machine path or environment data is added.
JSON help returns a pass envelope plus a help string. Parse failures return an
error envelope rather than the default argparse stderr. Windows and Linux may
emit their usual newline conventions; compare decoded results across platforms.
Use the exit code as well as status; do not scrape report prose.

```json
{"counts":{"external_refs":0,"files":1,"findings":0,"nodes":2},"findings":[],"status":"pass"}
```

Limits: at most 10,000 non-ignored directory entries for scene discovery, 2 MiB
per text input, 10,000 manifest entries, and 16 GiB per artifact. The utility
does not contact a provider or run a project; select a genuinely local,
quiescent input directory. UNC roots and Windows mapped remote drives are
rejected. Paths are checked for directory containment, link/reparse status,
regular-file type and hardlinks; opened files are compared to their checked
identity and metadata. This is not an OS sandbox or a guarantee against
adversarial concurrent filesystem changes; use a private immutable
fixture or stage. Never point it at a network-mounted directory.

## check-scenes

Scan .tscn and .tres text files below a directory containing a plain
project.godot file. Ignore .git, .godot, and .import directories.
Require a Godot 4 format=3 document header; inspect single-line section
attributes, locally declared node paths and external/sub-resource IDs.
Check external res:// paths without opening the referenced resource.
Detect resource calls outside quoted strings and semicolon comments,
including forward references. Declared parent paths must precede child
nodes. The checker is intentionally conservative: inherited/instanced
scene parent paths that aren't locally declared produce UNKNOWN_PARENT.
It does not resolve inherited scenes, UID-only paths, embedded binary
resources, multiline section headers, dynamic loads, signals, script
semantics, import state, editor behavior, or project execution.
It is a targeted lint, not a full Godot parser. Use an actual Godot
headless import and game-specific runtime tests for those claims.

Findings (exit 1): NO_SCENES, UNSAFE_PATH, DUP_HEADER, DUP_RESOURCE_ID,
MISSING_RESOURCE, UNSAFE_RESOURCE, UNKNOWN_PARENT, MULTIPLE_ROOTS,
DUP_NODE_PATH, NO_ROOT, UNKNOWN_RESOURCE_ID.
Malformed Godot headers/format, decoding failures, and I/O/limit failures
are exit 2.

## sim-combat

This is an original synthetic numeric fantasy fixture, not the combat engine
of any existing game. Each input must be a JSON object with exactly the
following fields:

```json
{
  "schema": 1,
  "max_rounds": 10,
  "actors": [
    {"id":"azure","team":"A","hp":10,"power":5,"guard":1,"speed":2},
    {"id":"ember","team":"B","hp":7,"power":4,"guard":0,"speed":1}
  ],
  "expected":{"winner":"A","rounds":2,"remaining_hp":{"azure":7,"ember":0}}
}
```

Two teams, 2..64 unique actor IDs (letters, digits, underscore or hyphen;
1..64 characters), integer hp 1..1,000,000, integer power/guard/speed
0..1,000,000, and max_rounds 1..1,000 are required. Boolean values are not
integers for this schema. Every actor needs an expected remaining HP.
Turn order: descending speed, then ascending ID. Living actors choose the
living opponent with lowest HP, then ascending ID. HP decreases by
max(1, power - guard) clamped to zero. Defeated units do not act. A round
begins only with both teams alive; stop when one team remains or the round
cap is reached (draw). The final HP and actions are bounded by initial
HP and rounds × actor count. No RNG, time dependency, scripts, realistic
weapon mechanics or external game simulation.

The exact expected winner, round count and HP map must match; findings
are EXPECTED_WINNER, EXPECTED_ROUNDS, EXPECTED_HP or SIM_INVARIANT.
A malformed fixture is exit 2. The outcome object records actual winner,
round count and remaining HP in JSON. These rules prove only this fixture,
not balancing, animation, enemy AI or actual Godot combat parity.

## verify-build

Manifest schema 1:
```json
{
  "schema": 1,
  "artifacts": [
    {"path":"relative/file.ext","size":123,"sha256":"<64 lowercase hexadecimal characters>"}
  ]
}
```

The example above illustrates fields, not a valid digest. Use the checked-in
manifest.json/sample.txt fixture for an executable example. The list must
be nonempty, size a bounded nonnegative integer, and digest exactly lowercase
hex. Each listed artifact is independently streamed to SHA-256; size and
digest must match. Reject duplicate paths under case-insensitive comparison,
absolute paths, traversal, Windows drive/device names, streams, path aliases,
links/reparse points, hardlinks, special files and a manifest listing itself.
No unlisted-file inventory, signature, package structure, provenance, or
runtime install claim is made. A manifest is only as trustworthy as the
authority from which it came. Use PublishPilot, project-native gates and
verified release receipts for actual release qualification.

Findings: UNSAFE_ARTIFACT, DUP_ARTIFACT, MISSING_ARTIFACT,
SIZE_MISMATCH, HASH_MISMATCH. Invalid manifest schema/JSON, limits, file
changes or I/O failures exit 2. Shared errors: INVOCATION, UNSAFE_INPUT,
IO, SCHEMA, INVALID_JSON, UTF8, INPUT_LIMIT, FILE_CHANGED; scene errors
also include PROJECT_ROOT, SCENE_HEADER and SCENE_FORMAT. Unknown fields
and duplicate JSON object keys are rejected. Error findings take precedence
over semantic findings.

## Verification

The temporary-fixture unittest suite invokes the actual CLI on Windows and
Linux in the existing repository runners. Tests cover each pass/fail/error
path, repeatable stdout, corruption, unsafe portable paths, hardlinks,
Windows directory junctions, symlinks where permitted, and POSIX FIFOs.
Platform features that are unavailable are explicitly skipped, not counted
as passed. Do not waive a native/project/packaging gate based on Gamegate.
