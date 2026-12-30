# OpsForge

OpsForge is a standard-library Python 3.12+ command-line tool for unattended
development preflights. It never runs Git, tests, target code, hooks, shell
commands, external providers or network requests. Supply a pre-generated
textual diff or a local data fixture, not a command. Only an explicit
ledger append writes a selected local ledger; other operations are read-only.
It reuses the reviewed Gamegate/SoftGate local path and JSON guards unchanged.

## Exact local examples

From the trusted aitools checkout:

```powershell
python -I -B tools/testing/opsforge.py impact --root fixtures/testing/opsforge --diff changes.diff --policy impact-policy.json --json
python -I -B tools/testing/opsforge.py diff-audit --root fixtures/testing/opsforge --diff changes.diff --policy audit-policy.json --json
python -I -B tools/testing/opsforge.py minimize --root fixtures/testing/opsforge --fixture trace.json --json
python -I -B tools/testing/opsforge.py minimize --root fixtures/testing/opsforge --fixture seed.json --json
python -I -B tools/testing/opsforge.py ledger query --root fixtures/testing/opsforge --ledger ledger.json --json
python -I -B harnesses/testing/test_opsforge.py
```

Use -I -B to isolate Python startup and avoid bytecode writes. Checked-in
examples are original synthetic data, not real project qualification.
The harness uses temporary copies of fixtures for all mutations.

## Automation contract

| Exit | ok | Meaning |
| --- | --- | --- |
| 0 | true | Selected operation passed |
| 1 | false | Policy/regression finding or nonreproducing fixture |
| 2 | false | Invocation, I/O, parse/schema, unsupported format or limit error |

With --json, stdout is one JSON object and a newline, no progress or stderr.
Required fields: ok, counts (integer counters including findings), findings
(sorted array of code, path, line, rule and message). Path is root-relative or
"."; line is an optional 1-based diff-file or added-source line number; rule
is an optional caller-supplied safe identifier. Each subcommand may return
additional data (changes, affected_tests, references, repro, minimality or
entries); JSON help returns a help string. Raw diff lines, unsafe paths,
matched forbidden literals and absolute machine paths are not reflected
in findings. No clock, random seed, or environmental data is added.
Repeated unchanged input produces equal reports. Omit --json for
human-readable output. Read exit code as well as ok.

Choose a genuinely local, quiescent root. Policy, diff, fixture, ledger and
entry paths must be portable forward-slash relative names below that root.
UNC roots, Windows mapped drives, traversal, NTFS streams/device aliases,
links/reparse points, hardlinks and special files are refused by the shared
guards. The utility is not an OS sandbox against malicious concurrent
filesystem mutations. Text files are UTF-8 (optional BOM), at most 2 MiB.
JSON schema 1 uses exactly the documented fields; duplicate object keys,
unknown fields, nonfinite numbers and invalid types are rejected. Separate
policy files for each command. Use approved synthetic or sanitized data:
reproductions and ledger results include selected data in the output.

## Pre-generated textual Git diff (impact and diff-audit)

Capture the exact candidate's diff in the intended local repository using a
reviewed Git invocation. For example, **run Git yourself** and save its
UTF-8 output to a separate file under the selected root:

```bash
git diff --no-ext-diff --no-textconv --no-renames --src-prefix=a/ --dst-prefix=b/ BASE HEAD -- > changes.diff
```

For other scopes, select the exact base/candidate or staged/unstaged inputs
yourself. Git is not invoked by OpsForge. The caller is responsible for
the diff's provenance, completeness and matching the selected checkout.
This is not a patch application or verification that content matches Git
objects. The check validates syntax and path bounds; non-deleted changed
files are checked for safe local existence.

The supported subset is the canonical non-combined textual Git unified diff:
each change begins with diff --git a/PATH b/PATH, optional regular-file
new/deleted mode (100644 or 100755), optional normal index line, exact ---
and +++ paths (one /dev/null for add/delete), one or more valid hunks. File
paths in the diff must be unquoted, whitespace-free and portable. Hunk old/new
counts must exactly match the body, ranges cannot overlap, and optional
"No newline at end of file" markers must follow content. Normal modifications,
nonempty additions/deletions and a truly empty diff are supported. Renames
and copies must be captured as delete/add (--no-renames). Quoted/space paths,
binary diffs, combined merges, symlink/submodule mode, mode-only and empty-file
add/delete without text hunks, unsupported metadata or malformed diff fail
closed (exit 2), never a clean report. Maximum 256 files, 2,048 hunks,
50,000 diff lines, and 1,024 findings; exceeding a bound is an error.

## impact

```json
{
  "schema": 1,
  "test_map": [
    {"source":"src/demo.py","tests":["tests/test_demo.py"]}
  ],
  "reference_files": ["config/scene.tscn"]
}
```

Map each changed source to the exact relevant test paths. An empty tests
list explicitly exempts a source. A path that is itself a mapped test is
recognized. Other unmapped changes (including config or documentation)
produce UNMAPPED_CHANGE rather than implying full coverage. Missing mapped
tests, missing non-deleted changed files, or missing/unsafe configured source
references produce findings. Every reference file is explicitly selected;
there is no recursive project scan. Plain literal path tokens, including
res:// paths, are matched with path-token boundaries to avoid prefix/suffix
substring matches. Return the changed files (status, added/deleted counts,
hunks), unique affected test paths, and exact reverse-reference pairs.
At most 128 reference files and 8 MiB total reference text, 1,024 pairs and
1,024 affected tests. References are simple literal matches, not a language
dependency graph: dynamic references, aliases, inherited scenes, imports,
generated paths, encoded strings and path spelling variations can be missed.
No semantic dependency completeness or actual test execution claim.

Findings: UNMAPPED_CHANGE, MISSING_TEST, MISSING_REFERENCE,
CHANGE_NOT_PRESENT and UNSAFE_TARGET. A missing named policy/diff,
malformed policy or input limit is an error.

## diff-audit

```json
{
  "schema": 1,
  "allowed_paths": ["src/","tests/"],
  "max_files": 2,
  "max_hunk_lines": 3,
  "max_added": 2,
  "max_deleted": 2,
  "forbidden": [{"id":"NO_PLACEHOLDER","literal":"FORBIDDEN_MARKER"}],
  "test_map": [{"source":"src/demo.py","tests":["tests/test_demo.py"]}]
}
```

Scope entries are exact relative file paths or directory prefixes
ending in "/". Scope and mappings use exact path spelling. Numeric
ceilings may be zero, are bounded by parser limits, and max_hunk_lines
counts additions plus deletions (excluding context). Each case-sensitive
forbidden single-line literal is 1..256 characters and ID is an ASCII identifier;
at most 100 rules. Match added lines only, one finding per rule/hunk.
No regex evaluation of caller-supplied patterns or raw source in output.

Every changed non-test path needs an explicit test map/exemption. Every
mapped test must appear as an added or modified file in the diff and
exist as a plain local file. Intentionally deleted source with no needed
remaining test change must be explicitly exempted (empty tests list).
This establishes only expected change coverage, not test adequacy.
Missing test mapping is not assumed to mean no test is needed.
Findings: SCOPE_CREEP, FILE_LIMIT, OVERSIZED_HUNK, ADDED_LIMIT,
DELETED_LIMIT, FORBIDDEN_ADDITION, UNMAPPED_CHANGE, MISSING_TEST_CHANGE,
CHANGE_NOT_PRESENT, UNSAFE_TARGET.

## minimize

Reproduction input is a bounded user-selected data fixture, not an
arbitrary test command or real runtime. It is important to verify the
actual project regression independently; this tool proves only the
documented predicate on data. No eval, shell, external test harness,
signal replay, network or real game execution. Output contains selected
data from the fixture, so use synthetic/sanitized inputs.

### Trace fixture

```json
{
  "schema": 1,
  "events": [
    {"kind":"noise","value":0},
    {"kind":"start","value":1},
    {"kind":"failure","value":3}
  ],
  "predicate":{"kind":"subsequence","field":"kind","values":["start","failure"]}
}
```

Each event is a flat JSON object with 1..16 identifier fields (letters,
digits, underscores; start with letter/underscore). Values are null,
Boolean, integer -2147483647..2147483647, or string up to 256 characters.
1..256 events. Subsequence matches ordered scalar values in one field
(not necessarily adjacent); comparison is type-strict (true is not 1).
Alternative count predicate requires a matching value at least a
bounded positive number of times:

```json
{"kind":"count_at_least","field":"kind","value":"failure","count":2}
```

The initial fixture must reproduce the built-in predicate or return
NOT_REPRODUCING (exit 1). Deterministic chunk deletion then single-event
deletion retains only reductions which still satisfy the predicate.
The final result is explicitly tested; every single-event deletion
must fail the predicate. This proves 1-minimal under single-event
deletion, not global minimum or a real application's failing behavior.
No field/value transformations or reordered events. At most 4,096
evaluations; budget exhaustion or invariant failure is exit 2 with
no claimed reduced repro. Counts report evaluations and accepted
reductions; repro contains the reduced trace and predicate.

### Seed fixture

```json
{"schema":1,"seed":1234,"predicate":{"kind":"seed_at_least","threshold":12}}
```

Seed and threshold are nonnegative integers up to 2147483647. This
deliberately simple monotone threshold predicate is not RNG or actual
game seed replay. Verify original predicate, use deterministic bounded
binary search, and prove result still reproduces and one lower seed
does not (unless zero). Report the smallest nonnegative integer for this
predicate. For arbitrary project-specific seeds or opaque failing tests,
use an independently reviewed test harness instead.

## ledger

Local schema 1 ledger holds at most 500 entries; file input is a strict JSON
document. An entry is short metadata, not an arbitrary log or free-text data:

```json
{"id":"R-001","key":"sample-regression","date":"2026-12-23","status":"open","labels":["synthetic"]}
```

IDs, keys and up to 16 distinct labels are ASCII letters/digits/underscore/
dot/hyphen, start with a letter/digit and up to 64 characters. Date must
be supplied by caller (valid YYYY-MM-DD); status is open or fixed.
No timestamp generated. Record a later status as a new ID with the same key.
Query filters by optional exact --key, --label and --status, sorts date
then ID; --limit 1..500 (default100). Counts show total entries, matches
and returned, and entries payload contains the bounded records.
Missing ledger, malformed reading, invalid query or duplicate ID in
the ledger is exit 2; empty query result is a pass.

Explicit append example (copy the checked-in fixture to an approved
writable scratch directory first; never update the tracked example):

```powershell
python -I -B tools/testing/opsforge.py ledger append --root C:/approved/scratch/opsforge --ledger ledger.json --entry entry.json --json
```

The entry file must be distinct from the ledger and its lock. Duplicate
same ID plus same normalized metadata is idempotent no-write pass; different
metadata yields DUPLICATE_ID, exit 1. Append validates the whole input
ledger, creates a same-directory exclusive .lock sidecar to serialize
cooperative writers, refuses existing/busy locks (LEDGER_BUSY, exit 2),
and writes via a flushed same-directory temporary file and atomic
no-clobber creation or identity/size/mtime-checked replacement. Only
its own lock and temporary file are cleaned up. New directories are
not created. A crashed process may leave a stale lock; an operator
must independently confirm no writer is active before clearing any
existing lock. Query is read-only and does not create a lock. This
protects cooperating writers, not uncooperative concurrent changes;
use a private quiescent directory, not an adversarial shared filesystem.

## block-diff

Compare two explicitly identified Markdown requirement lists or design drafts.
This is an opt-in version 1 format, not a general Markdown parser, semantic
diff, requirement approval, or revision history. Use synthetic or sanitized
files. Every top-level block starts with exactly `## [ID] Title` at column
one. IDs are 1..64 ASCII letters, digits, underscores, dots or hyphens, and
start with a letter or digit. IDs are case-sensitive; duplicates (including
case-only duplicates) and case-only changes between files are rejected.
Use no introductory text or unmarked H1/H2 headings; nested H3+ headings are
body content. Setext headings and standalone lines of equals/hyphens are
unsupported. Ordinary matched backtick or tilde fences may contain heading
examples. Unclosed fences, missing IDs, empty documents, excessive inputs
and invalid UTF-8 fail closed. No ID is inferred from text or position.

Example `before.md`:

~~~markdown
## [REQ-A] Export
Write the file locally.

## [REQ-B] Restore
Keep the old settings.

## [REQ-C] Legacy
Use the old menu.
~~~

Example `after.md`:

~~~markdown
## [REQ-B] Restore
Keep the old settings.

## [REQ-A] Export
Write a CSV file locally.

## [REQ-D] Preview
Show the output location.
~~~

Run on two explicitly selected Markdown files in one approved local root:

```bash
python -I -B tools/testing/opsforge.py block-diff --root /approved/synthetic --before before.md --after after.md --json
```

Exit 0 means the comparison completed, not that the documents are approved
or identical. Exit 2 means an invalid or unsafe input. No files are written.
The report contains IDs and counts only, not headings or body text. For the
example, `blocks.format_version` is 1, changed REQ-A, unchanged REQ-B,
inserted REQ-D, deleted REQ-C, `relative_order_changed` true and
`rank_changed` [REQ-B, REQ-A]. Omit --json for concise human output.

Text comparison preserves titles and interior content after LF/CRLF and
trailing blank-line normalization. Initial blank lines before the first
block are ignored. Reordering compares just the relative sequence of common
IDs, so inserts/deletes alone do not falsely report reordering. Rank changes
describe changed positions among common IDs, not which block the author
moved. A changed block may also participate in reordering. The material
bound is 256 blocks, 50,000 lines and the existing 2 MiB text limit per
file. Unsupported Markdown syntax can require preparing a separate explicit
ID-format copy; never modify the approved original to make a check pass.
Identity depends entirely on the supplied IDs. Split/merge/rename lineage,
meaning, approval, and hidden or missing requirements outside these two
selected inputs are not inferred. The caller should retain original drafts
and review changed requirements using the project approval workflow.

## Common errors and tests

Errors include TOOL_DEPENDENCY, INVOCATION, POLICY_PATH, SCHEMA,
INVALID_JSON, UTF8, IO, UNSAFE_INPUT, INPUT_LIMIT, FILE_CHANGED,
FINDING_LIMIT, DIFF_FORMAT, DIFF_PATH, DIFF_LIMIT, REFERENCE_LIMIT,
EVALUATION_LIMIT, MINIMIZER_INVARIANT, LEDGER_MISSING, LEDGER_BUSY.
Errors take precedence over policy findings.

The actual CLI temporary-fixture suite is integrated in Windows/Linux
CI. It includes a real Git-generated text diff from a new synthetic
local repository (the test harness generates that diff; CLI does not
invoke Git), add/delete and no-newline cases, malformed and unsafe
diffs, exact reference boundaries, limits, literal redaction, unchanged
repeatable JSON, minimality/nonreproduction, ledger append/query,
duplicate/conflict, concurrent cooperative append and lock refusal,
hardlink/symlink/junction/FIFO cases and actual example invocations.
Platform skips are explicit. These are preflights, not substitutes for
project-native, security, device, integration or release verification.
