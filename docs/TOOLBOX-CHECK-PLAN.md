# Select checks for a saved Git change

Use `check-plan` to put the checks for changed files first. It reads two
saved Git revisions and a reviewed check list. It does not run tests.

    & 'E:\DevTools\Toolbox.ps1' check-plan --repo E:\Repo\Example --base COMMIT --head HEAD --recipe E:\Path\checks.json

Use your project's reviewed check list. See the
[Change-to-Check Planner](CHANGE-TO-CHECK.md) for its format. The
[starter check list](../fixtures/testing/toolbox-check-plan/starter.json)
is an example. It is not a substitute for the project's release rules.

The plan looks at both names when it sees a file rename. It reports files
that do not match any rule. A file with no rule still needs review. The
plan keeps every check marked as always required, including release checks
and manual checks. It does not waive another project requirement.

The base must be part of the selected newer revision's history. The
command does not read or change uncommitted edits. It uses local Git
only and does not contact GitHub. It gives each selected check a count
and the first twelve matching paths, to keep the output short.

- Exit 0: a plan is ready.
- Exit 1: some changed paths need review.
- Exit 2: the recipe or the Git revisions could not be used.

No exit result means that a test passed. Run the selected tests separately
and record their actual results.

## Record review coverage for the same saved change

Add `--coverage` to the command above to see every changed path, including
both names of a rename. The normal compact check list and all required release
checks stay unchanged. Coverage includes the exact base and head commit,
recipe SHA-256 and SHA-256 of the Git raw, NUL-delimited tree-object change
manifest (full object IDs, modes and names, rename detection at 50%). This is
not the SHA-256 of a textual patch. Uncommitted edits are not included.

```powershell
python -B tools/testing/toolbox-check-plan.py --repo <worktree> --base <commit> --head <commit> --recipe <checks.json> --coverage
```

Copy the five binding fields from `coverage` into a separate local JSON file.
Add one entry per path you inspected. For example, with real binding values
from your own run, the request shape is:

```json
{
  "schema_version": 1,
  "base_commit": "<from coverage>",
  "head_commit": "<from coverage>",
  "recipe_sha256": "<from coverage>",
  "change_manifest_sha256": "<from coverage>",
  "entries": [
    {"path": "README.md", "state": "reviewed", "reason": "Inspected the saved text", "lines": [
      {"side": "after", "start": 1, "end": 2, "check_id": "docs"}
    ]},
    {"path": "generated.md", "state": "generated", "reason": "Needs separate generator review", "lines": []}
  ]
}
```

Use `--review-evidence <review.json>` to validate the binding and entries.
States are `reviewed`, `excluded`, `generated`, or `skipped`; missing entries
remain `unknown`. All supplied states need a nonempty reason. A path can have
no matching check. Exclusion, generated output, skipped review, unknown or an
unmapped path keeps the result at exit 1 (`review_required`), even if the
remaining paths have reviewed claims. A complete set of mapped, declared
reviewed paths returns exit 0 **only for coverage and the suggested plan**.
An empty change still does not run a gate.

Optional line references use one-based inclusive lines in the selected before
or after committed ordinary UTF-8 text blob. The referenced check must match
that path in the reviewed recipe. A renamed file has two entries, with the
old `before` and new `after` sides. A deletion has only `before`; an addition
has only `after`. The tool checks that the referenced line exists; it cannot
verify the meaning of the reviewer claim, whether the rule was applied, or
whether the source is correct. No source text is returned. No code, external
Git diff driver, scripts, model, network or provider API is run. A stale
binding, malformed entry, duplicate path, invalid line/check, unsupported
change or unreadable source refuses with exit 2. Limits: 512 paths, 64 KiB
review request, eight line references per entry, 1 MiB per selected text
blob and 8 MiB total selected source. Git metadata reads use the existing
local read-only helper; not a security sandbox for a hostile repository.
Keep result JSON local unless reviewed for private paths and review notes.

Review coverage complements [draft review](TOOLBOX-DRAFT-REVIEW.md), never
replaces code review or required tests. It was inspired by the changed-file
coverage and structured review approach in [Open Code Review](https://github.com/alibaba/open-code-review),
without importing its runtime or sending source to a separate provider.

For a release handoff, preserve the exact head commit in the review and
test records. Apply the actual native checks separately. The optional
[ordered status replay](TOOLBOX-STATUS-REPLAY.md#optional-ordered-release-observations-v2)
can retain reviewed milestone observations with an exact current context;
[release-evidence](TOOLBOX-RELEASE-EVIDENCE.md) checks cited artifact and
receipt bytes. None of these tools substitutes for execution evidence.

## Windows activation setup preflight

Before a Windows test uses PowerShell, Python, .NET or native file metadata,
perform the following short manual review. It catches setup failures before
an app, VM or compiler starts. It is not a behavior test or release gate.

The starter recipe selects the early manual check
`windows-setup-preflight` for the four example paths in `scripts/windows/`
(activation, launcher, metadata reader and its contract). Adapt the exact
paths to the reviewed project; do not use the examples as a real project
inventory. This generic recipe selects the check when one of those paths
changes. For a dedicated Windows activation job that requires this check
on every run, set its `always` field to `true`: even an empty or docs-only
change then retains it. The release check is always retained. An unknown
changed path still needs review. No plan result means a check ran.

1. **Resolve commands.** Use unique function names; inspect `Get-Command`
   for the expected type and source, and module-qualify standard commands
   such as `Microsoft.PowerShell.Utility\Get-FileHash`. Do not change
   aliases or user profiles to fix resolution.
2. **Check actual .NET signatures.** Inspect the installed runtime's
   method metadata for static/instance form, argument types and order.
   A valid-looking script can call the wrong overload. For example,
   verify the locally available `FileSystemAclExtensions.CreateDirectory`
   signature; do not create a directory during this passive review.
3. **Keep Windows paths as data.** Use fixed source and an argument
   list, not nested source strings containing paths. Parse the exact
   prepared source (and fixed embedded entry, if any) without evaluating,
   importing or loading it. Inspect the actual argument vector, executable
   and pins. Use synthetic space, trailing-separator, non-ASCII and
   quote-as-data cases. Syntax alone does not prove Windows behavior.
4. **Parse UTC once.** Require an unambiguous UTC timestamp at the JSON
   boundary. If PowerShell already returned a UTC DateTime, subtract it
   directly from UtcNow; do not stringify and parse it again. For a
   string contract, parse once. Reject missing, ambiguous, local,
   future or stale values. Record the actual age and failed predicate
   immediately before launch; never reconstruct an unlogged failed sample.
5. **Compare security metadata using the same method.** An earlier
   allowlist-only receipt is not a historical raw ACL descriptor.
   Verify the current allowed principals, rights and flags; compare exact
   raw descriptors only when the observation method and meaning match.
   Record a fresh baseline separately; do not silently normalize a
   difference or change an existing ACL to pass.
6. **Record the failed comparands.** Keep the expected and observed hash
   (only if computed), native volume/file identity, link count, size,
   mode, attributes, birth and write time, ACL/control and streams.
   Compare path and held-handle observations; record each API's ctime
   separately before/after, and access time separately when reads change
   it. State which exact predicate refused. A generic identity error is
   not evidence of a byte mismatch or tampering.

Before any approved launch, recheck exact source/tool/argument pins,
ordinary disjoint paths, live resource availability and workload
ownership. Preserve measured rows, raw logs and the phase that stopped;
do not automatically retry or fall back. Keep private paths and raw
descriptors in local evidence, not shared fixtures.

The [candidate check](TOOLBOX-CANDIDATE-CHECK.md) and
[candidate run](TOOLBOX-CANDIDATE-RUN.md) can prepare or verify their
reviewed Linux sandbox Python checks. They do not test Windows native
metadata or loader behavior. Use the project's existing qualified
bounded native process and actual behavior checks afterwards.
