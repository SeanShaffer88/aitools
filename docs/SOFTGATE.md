# SoftGate

SoftGate is a standard-library Python 3.12+ offline software-development gate.
It reads an explicit policy and selected local files. It does not execute or
import target code, run project hooks, launch compilers or subprocesses, or
use a network service. Normal checks are read-only. Only the explicit
check-surface --update-snapshot operation can change the selected snapshot.
The trusted Gamegate sibling provides the shared bounded local path, regular
file, strict JSON and SHA-256 helpers.

## Run the original synthetic examples

From the repository root with Python 3.12 or newer:

```powershell
python -I -B tools/testing/softgate.py check-surface --root fixtures/testing/softgate --policy surface-policy.json --json
python -I -B tools/testing/softgate.py check-hygiene --root fixtures/testing/softgate --policy hygiene-policy.json --json
python -I -B tools/testing/softgate.py check-artifacts --root fixtures/testing/softgate --policy artifact-policy.json --json
python -I -B tools/testing/softgate.py check-layout --root fixtures/testing/softgate --policy layout-policy.json --json
python -I -B harnesses/testing/test_softgate.py
```

The supplied source files and test-presence markers are synthetic. They
are not product tests. The Python source intentionally fails if imported;
SoftGate reads its syntax without importing it. Run the verified CLI from
the trusted aitools checkout; use -I -B as above to isolate Python startup
and avoid bytecode writes. --root is a local directory and --policy is a
portable, forward-slash relative path within it. The CLI accepts --json
before or after the subcommand. Omit it for a short human report.

## Machine contract

| Exit | ok | Meaning |
|---:|---|---|
| 0 | true | Selected checks passed |
| 1 | false | Policy findings |
| 2 | false | Invocation, invalid input/schema, parse, limit or I/O failure |

--json produces exactly one object plus a newline on stdout, no progress
or stderr. Required fields: ok, counts (integer counters including findings),
and findings (sorted array of code, path, symbol, message). Symbol is null
when not applicable. Path is portable root-relative or "."; raw unsafe paths,
matched strings, source snippets and command arguments are not echoed.
No timestamps or random identifiers in reports. A JSON help request returns
the same envelope with an additional help string. Read the exit code as well
as ok. Deterministic repeated inputs yield the same report; platform line
endings may differ in the serialized bytes between OSes.

Schema version 1: each policy is a distinct JSON object below, with exactly
the documented fields. Unknown fields, duplicate JSON keys, nonfinite numbers
and boolean values where integers are required are rejected. Text is UTF-8
(with optional BOM) and limited to 2 MiB per file. At most 128 source paths,
128 declaration exports, 100 literal rules, 10,000 surface symbols, findings
and artifact inventory entries. Manifest artifacts are bounded at 16 GiB
each and 32 GiB total. Root and file guards reject unsafe paths, UNC and
Windows mapped remote drives, traversal, NTFS alternate streams/device
aliases, links, reparse points, hardlinks and special files. Inputs must
be genuinely local and quiescent. These checks are not an OS sandbox;
do not use against a concurrently changing adversarial filesystem.
The explicit snapshot update requires a filesystem supporting atomic
same-directory replacement and hardlink creation for first-write no-clobber.

## check-surface

```json
{
  "schema": 1,
  "sources": ["src/demo.py"],
  "declarations": ["declared-api.json"],
  "snapshot": "surface.json"
}
```

At least one source or declaration export is required. Automatic source
inspection is Python .py only, parsed with Python 3.12 syntax. Unsupported
automatic source extensions fail closed. It records public (non-underscore)
module-level functions, async functions, class declarations, direct
class methods, constructors (__init__/__new__) and public direct name bindings (including nested classes).
Function and method signatures capture ordered parameter names, positional-only,
positional-or-keyword, variadic and keyword-only kinds, and required/default
presence. Overloads with the same key are represented by distinct shapes.
Default literal values, annotations, base classes, decorators, runtime
exports, conditional/imported/re-exported or generated members, dynamic
declarations, and semantic behavior are not extracted.

Literal flags matching --long-name or -x from syntactic dotted receiver
.add_argument(...) calls are tracked by written receiver and flag, e.g.
parser:--accent. The receiver can be a named argparse parser, but its runtime
identity is not proved. No inference of dynamic flags, CLI positional
arguments, repeated flags on distinct runtime parsers with the same written
receiver, or flag behavior/default/required changes. Use a reviewed
declaration export for these other requirements.

### Reviewed language-neutral exports

A declaration export is independently prepared or reviewed data from any
language, including Rust and C#. SoftGate does not run a compiler or
authenticate how the export was derived. It checks the referenced path is a
plain existing file in root and snapshots the supplied normalized record.
Example:

```json
{
  "schema": 1,
  "entries": [
    {"path":"src/lib.rs","kind":"symbol","symbol":"fixture.count","signature":"fn(value:u32)->u32"},
    {"path":"src/lib.rs","kind":"cli_flag","symbol":"cli:--count","signature":"value:u32 required"}
  ]
}
```

Symbol identifiers use dot-separated identifiers (normalize Rust namespaces
or C# qualified names before export); flag identifiers are receiver:--name or
receiver:-n. Signature is nonblank text up to 4096 characters, without literal
source bodies, sensitive values or credentials. Whitespace runs are normalized
and SHA-256 stored instead of raw signature text. Distinct signature hashes
are supported for overloads; duplicate records are invalid. Changes in the
export, not compiler semantics, are detected. A stale export can produce a
false pass, so independently generate/review it at each candidate revision.

### Snapshot workflow

By default a missing snapshot is policy failure, and additions, removals and
changed signatures are findings. Read and review differences before approving
an explicit snapshot update:

```powershell
# Use a separate writable synthetic fixture or approved target-root copy.
python -I -B tools/testing/softgate.py check-surface --root fixtures/testing/softgate --policy surface-policy.json --update-snapshot --json
```

The update creates the exact configured snapshot if absent or atomically
replaces a valid existing snapshot after rechecking identity/metadata.
No update on malformed input, missing source, unsafe path, duplicate
declarations or invalid existing snapshot. The chosen JSON snapshot must
be distinct from policy, sources and exports. The parent must already
exist; no directories are created. Temporary files are same-directory
and removed after success/failure. Counts report added/removed/changed
even for explicit update; update success has no findings. No other command
accepts --update-snapshot. A versioned snapshot contains sorted entries
with path, kind, symbol and signatures; Python parameter shapes are
canonical encoded arrays and declared records use signature hashes.

Findings: SNAPSHOT_MISSING, SURFACE_ADDED, SURFACE_REMOVED, SURFACE_CHANGED.
Unsupported automatic source, malformed source or snapshots, and unsafe
snapshot/input paths are errors (exit 2).

## check-hygiene

```json
{
  "schema": 1,
  "sources": ["src/demo.py","src/lib.rs"],
  "forbidden": [{"id":"PLACEHOLDER","literal":"FORBIDDEN_MARKER"}],
  "deny_network": true,
  "deny_io": true,
  "tests": [
    {"source":"src/demo.py","test":"tests/demo_test.py"},
    {"source":"src/lib.rs","test":"tests/lib_test.rs"}
  ]
}
```

Explicit sources only: do not scan unrelated files. Literal rules are
case-sensitive plain substrings, including comments/strings; an ID is
a short ASCII identifier and literal is 1..256 characters. No arbitrary
regex evaluation. One finding per matching rule/file; literals are never
reflected in output. Non-Python Rust/C#/TS/TSX/JS/JSX files require at
least one configured literal rule and are scanned only as UTF-8 text.
The report counts automatic Python and literal-only source files
separately. Explicit rules must match the actual conventions for each
selected non-Python language.

Python AST sink checks are optional, recognizable call heuristics only.
Network recognizers include socket, urllib.request, http.client, requests,
httpx, aiohttp, ftplib, smtplib and urllib3 names; filesystem/process
recognizers include known builtins, os, shutil, subprocess, tempfile
calls and familiar file-method names. For example, an imported requests
alias is resolved syntactically; unknown receiver methods such as
.write_text are conservative matches. Alias resolution is approximate
across lexical scopes; shadowing, indirection, runtime bindings,
reflection or alternate libraries can create misses or false positives.
No claim of complete sink discovery or runtime prevention. No automatic
Rust/C#/TS sink extraction.

Every selected source needs one explicit test-file mapping. A mapped
test must be a nonempty plain local file distinct from the selected
sources. The check is presence only; it does not infer test coverage,
execute tests or judge their quality. Multiple sources may intentionally
map to the same test file.

Findings: FORBIDDEN_PATTERN, NETWORK_SINK, IO_SINK,
MISSING_TEST_MAPPING, MISSING_TEST, EMPTY_TEST, UNSAFE_TEST.

## check-artifacts

Root contains a manifest and a separate selected artifact directory.
Example policy:

```json
{
  "schema": 1,
  "artifact_dir": "staged",
  "manifest": "artifact-manifest.json",
  "required": ["sample.txt"],
  "allow_unlisted": false
}
```

Manifest format:

```json
{
  "schema": 1,
  "artifacts": [
    {"path":"sample.txt","size":26,"sha256":"<64 lowercase hexadecimal characters>"}
  ]
}
```

The digest above is illustrative; use the checked-in manifest for a valid
example. Manifest and policy must be outside artifact_dir. Manifest and
required paths are exact forward-slash paths relative to artifact_dir.
The manifest is nonempty; required may be empty. Every listed artifact
must be a plain file and match its exact size and SHA-256, streamed in
bounded chunks. Sizes that already differ fail without unnecessary hashing.
Detect case-insensitive duplicates, and require exact spelling from the
actual directory inventory on all platforms. Missing required files or
missing layout fail; extra files fail unless allow_unlisted is true.
Unsafe links, reparse points, hardlinks and special files in the inventory
fail even with allow_unlisted; never follow them. Empty unlisted directories
are allowed; required layout entries are files, not empty directories.

Findings: UNSAFE_ARTIFACT, DUP_ARTIFACT, DUP_LAYOUT, MISSING_LAYOUT,
REQUIRED_UNLISTED, REQUIRED_MISSING, UNLISTED_ARTIFACT, MISSING_ARTIFACT,
SIZE_MISMATCH, HASH_MISMATCH. I/O/parse errors take precedence over policy
findings. This is not signature, package-format, runtime behavior or
release provenance verification; a manifest is only as trusted as its
source. Keep project-specific release and native tests.

Common errors: TOOL_DEPENDENCY, INVOCATION, POLICY_PATH, SCHEMA, UNSAFE_INPUT, IO,
INVALID_JSON, UTF8, INPUT_LIMIT, FILE_CHANGED, FINDING_LIMIT,
UNSUPPORTED_SOURCE, SOURCE_PARSE, SYMBOL_LIMIT, UNSAFE_SNAPSHOT.
All checks use deterministic sorted results.

## Verification

The actual-entrypoint temporary-fixture suite is integrated into both native
Windows and Linux repository CI gates. It checks pass/fail/malformed input,
explicit snapshot creation/replacement/refusal, immutable ordinary checks,
language-neutral declaration changes and literal-only language handling,
escaped paths, hash corruption, forbidden and missing-test findings, JSON
repeatability, hardlinks, symlinks where supported, Windows junctions, and
POSIX FIFOs. Platform skips are recorded rather than counted as passes.
This is a reusable preflight only, not a substitute for the required
project-native tests, release checks or independent security review.

## check-layout (reported rectangle assertions)

Run the existing SoftGate CLI on a deliberately selected, already collected
layout snapshot, not an application:

    python -I -B tools/testing/softgate.py check-layout --root fixtures/testing/softgate --policy layout-policy.json --json

The supplied three synthetic cases represent a Windows physical-pixel
negative-origin client, a fractional CSS-pixel browser viewport, and a Godot
viewport HUD. They are invented data, not captures from an actual installation,
browser or game. The example checks 21 explicit rules; overlapping decoration
is intentionally outside the relevant rule pairs.

The policy has exactly schema:1 and cases, a nonempty array of at most 16
case records. Each case has id, snapshot (portable relative JSON filename
under the selected root), context and rules. IDs are literal case-sensitive
ASCII identifiers (letters initially, letters/digits/underscore/hyphen after,
1-64 characters); snapshot paths must be unique, even ignoring case.
Each snapshot has exactly schema:1, caseId, context, complete (boolean), and
nodes (up to 1,000 records). Each node has id and rect and may optionally
report visible, enabled, focused (boolean) or hitTarget (literal ID or null).
Do not include labels, paths, screenshots, text/value contents, or native
process identifiers. Rectangles are [x, y, width, height], finite numeric
values, absolute origins at most 1,000,000 units and nonnegative extents at
most 1,000,000 units. Booleans are not numbers. Negative viewport origins and
fractional coordinates are supported. Viewport extents must be positive.

Context has exactly surface, renderEngine, coordinateSpace, dpi, scale,
theme, locale and viewport. Use explicit stable identifiers for surface,
renderEngine, theme and locale; coordinateSpace is physical-px, css-px or
godot-viewport-px. DPI is a finite value in [1,1000], scale in [0.1,10];
these are reported values, not independent display measurements. The
viewport is the declared client/work/viewport rectangle for this case,
not necessarily the whole screen. Use the same coordinate system throughout
each case. For game viewport data record the selected nominal or observed
DPI/scale explicitly in the source fixture evidence; no implicit platform
conversion is applied here. All context fields must match exactly (numeric
equality); do not normalize, compare or convert between different spaces,
scales, themes, locales, rendering engines or sizes. Case coverage is
explicit, not exhaustive: complete=true is the producer's assertion that
the selected scoped layout data is complete. Incomplete, ambiguous and
context-mismatched reports fail the selected case; they cannot support a pass.

Each case has 1-128 exact rules with unique id and kind. All distances are
finite, nonnegative (except signed anchor offset); values in the same bounded
units as the case. The reserved target @viewport is allowed only for contains
within or anchor target. Other targets are literal reported node IDs.

| Rule kind | Additional required fields | Verification |
| --- | --- | --- |
| contains | child, within, tolerance | Positive child and parent rectangles; all edges inside the selected parent or viewport, with explicit outward tolerance |
| min_size | node, width, height | Width and height meet positive declared minimums |
| nonoverlap | first, second, gap | Positive rectangles separated by at least gap along either axis; edge touching passes at gap 0 |
| order | first, second, axis (x or y), gap | Positive first rectangle ends at least gap before second begins on the selected axis |
| anchor | node, edge, target, targetEdge, offset, tolerance | Corresponding-axis edge difference matches signed offset within tolerance; supported left/right/top/bottom/center_x/center_y |
| state | node, property (visible/enabled/focused), expected | Explicit reported boolean matches; absent fact is not false |
| hit | node, target | Explicit reported hitTarget matches a node ID; absent fact is not a negative hit, explicit null is a negative hit |

Only the declared pairs, targets and rules are checked; there is no global
overlap sweep. For example, drawing text over a background intentionally
overlaps it; do not assert nonoverlap unless the controls ought to be separated.
Missing targets and missing reported state/hit facts fail, even if other
assertions pass. Invalid field types, unexpected fields, unsafe paths,
duplicates in policy declarations, oversized input and I/O failure are error 2.
Duplicate reported node IDs are an ambiguous observation (finding 1).
The existing machine envelope and exit codes remain unchanged. Layout counts
include cases, complete_cases, rules, checked, passed and findings. Incomplete
context/coverage cases and missing facts/targets are not counted as checked.
Findings identify only reviewed policy path and bounded declared case/rule IDs,
not actual rectangle values, arbitrary observation text or raw images. Only
a local quiescent tree is supported; existing 2 MiB per JSON limit applies
(16 selected snapshots maximum), no GUI, native API, screenshot decoder,
subprocess, game engine or application is invoked.

This is a **reported geometry assertion**, not pixel/image comparison, native
clipping or rendering proof, contrast/text legibility, keyboard traversal,
MSAA/UIA provider verification, or proof of actual hit-testing. A reported
visible/focused/hit value can be false or stale; the checker cannot verify its
provenance. Keep the source fixture/candidate and context evidence separately,
inspect actual screenshots and record actual native click/focus/scroll/scale
results for relevant project checks. Reuse the workbench's existing
Compare-UiSnapshot/Test-WindowsUi, the Windows qualification lab's scoped
observers, the product's AppWrap layout harness, or Godot visual regression
and accessibility tools as applicable. Those existing tools are not duplicated.
Use this selected rule check for a targeted layout regression when appropriate;
it does not waive any required full project/release gate.
