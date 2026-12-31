# Local status replay

A small offline display helper for an existing Workstream assignment or Project
Desk handoff. It borrows event ordering and decision history, not a hosted UI,
approval service, or coordinator. Existing Toolbox queues already bind a
reviewed plan to their input bytes and record interrupted owners; Project Desk
checks candidate files and reported test results. Worker Receipt verifies named
read-only inputs and outputs. Keep using those tools for actual evidence.

The gap is a compact ordered history that distinguishes queued, running,
blocked, cancelled, stale and verified status from pending, approved, rejected
and stale **reported** decisions when work is interrupted or restarted.
This helper does not launch or monitor work. It never grants permission,
authorizes a release, validates an identity, verifies the underlying evidence
contents or proves a check passed. It has no network, subprocess, model, hooks,
credentials, background service, HTML or recorder. Its input is a saved history,
not a command list.

## Try the synthetic example

From the aitools root, with Python 3.11 or newer:

```powershell
$fixture = Join-Path (Get-Location).Path 'fixtures/testing/toolbox-status-replay/example.json'
$digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $fixture).Hash.ToLowerInvariant()
python -I -B tools/testing/toolbox-status-replay.py $fixture `
  --reviewed-ledger-sha256 $digest --expected-checkout-sha256 ('a'*64) `
  --expected-source-revision ('b'*40) --expected-plan-sha256 ('c'*64) `
  --reviewed-evidence-sha256 ('f'*64) --reviewed-evidence-sha256 ('1'*64)
python -I -B harnesses/testing/test_toolbox_status_replay.py -v
```

The fixture intentionally uses fake hashes and synthetic reported decisions;
it does not establish a real worker or actual approval. The example returns
verified with an approved decision and authority none. It demonstrates the
replay contract only.

The focused suite includes a bounded, original single-edge conformance matrix:
42 lifecycle combinations (six documented states by seven events), 18 decision
activity combinations (six states by request/approve/reject), and three complete
or partial two-milestone verification prefixes. Its expected results are declared
from the contract below, not copied from the implementation transition map.
Each case first replays a valid state witness; refusal cases require the actual
transition error, not an unrelated validation failure. This covers e.g. restart
from verified/cancelled/stale, refusing cancel after verification, and decisions
before start or while blocked. It is not exhaustive across arbitrary histories,
concurrent actors, filesystems, or real evidence, and does not prove a release
or automatically authorize work. The existing separate replay and CLI tests
remain required.
## Prepare real local inputs

Use one trusted, explicitly selected ordinary UTF-8 JSON file outside the
checkout for each workstream (up to 256 KiB and 512 events). Supply an absolute
lexical path without parent traversal; do not resolve links first. On Windows
only fixed drive-letter roots are allowed (no UNC, mapped network drive,
removable drive, device or alternate stream). The helper refuses symlinks or
reparse points in the path and checks the opened regular file identity, size
and readback before matching its digest. These checks do not make it race-proof
or a sandbox against a concurrent malicious writer. On other systems, use a
trusted local filesystem, not a network mount. Preserve earlier
histories; do not replace or edit them just to remove a blocker. The header is
exactly schema "local-status/v1" and events (an array). Each event includes:

- seq: consecutive integer starting at 1.
- attempt: positive integer starting at 1; increase by exactly one on restart.
- checkout_sha256: digest of an independently reviewed checkout identity or
  snapshot record. Include sufficient checkout identity to distinguish separate
  worktrees. This is not a hash of the current entire filesystem.
- source_revision: full lower-case Git object ID (40 or 64 hex characters).
- plan_sha256: digest of the exact independently reviewed saved plan.
- kind: event type listed below.

No extra fields are accepted. For actual use, the operator must independently
obtain the current checkout identity, full revision and current plan digest
using the relevant existing checkout and plan tools. Independently review the
ledger file bytes and each recorded evidence file, verify its SHA-256, its
scope and what it proves. Pass those exact pins to the CLI. Do not copy a
ledger's claimed hashes as independent pins. The helper does not derive file
hashes except the selected ledger, parse actual worker receipts, establish
freshness/authenticity, detect concurrent history replacement or establish
that all events were recorded. If any of those checks are needed, perform
them separately with reviewed tools. Keep sensitive evidence and file paths
out of the history.

| Event | Allowed prior state | Result | Additional fields |
| --- | --- | --- | --- |
| queue | first event only | queued | none |
| start | queued | running | none |
| block | running | blocked | none |
| cancel | queued/running/blocked | cancelled | none |
| stale | queued/running/blocked/verified | stale | none |
| restart | blocked/cancelled/stale/verified | queued, new attempt | none |
| verify | running | verified (reported evidence digest matched) | evidence_sha256 |
| request | queued/running/blocked | pending decision | decision_id, proposal_sha256 |
| approve / reject | queued/running/blocked, exact pending decision | approved/rejected | decision_id, proposal_sha256, evidence_sha256 |

All events except restart must use the current attempt and exact context.
Restart creates a new attempt, even if the checked-out source and plan happen
to match. Decision IDs are never reusable within a history and must match
[A-Za-z0-9][A-Za-z0-9_.-]{0,63}. The approve/reject event must match the pending
request's exact proposal digest and independently reviewed evidence digest.
Each evidence digest may be consumed once within a history. A verified status
does not mean every decision is approved or every project gate passed. A
decision never causes a status transition or starts work.

Cancel, stale and restart invalidate previous decisions. The final context
must match the three independently supplied current pins or the display result
becomes stale and the verification digest is cleared. Earlier decision evidence
remains recorded but must not be used as current approval. The reference
"verified" state only means a reviewed digest was supplied and the reported
event sequence is consistent.

Exit 0 means valid replay with matching current context and non-stale state
(including blocked or cancelled). Exit 1 means stale view. Exit 2 means
malformed, unsafe input, mismatched digest, missing evidence pin or invalid
event order; no status view is returned. No exit is a project gate or execution
authority. A matching digest does not establish who created or approved a
record. The caller must supply verified evidence and independent authorization
where applicable.

## Optional ordered release observations (v2)

Keep the existing v1 display mode for workstreams. For an exact package
readiness handoff, v2 requires a separately reviewed order of observations
and a distinct receipt for each one. It does not run the checks or validate
the meaning of the receipts. The independent reviewer must use the actual
project checklist, current source, exact package hashes, test environment,
and original test output. Bind that scope into the reviewed plan digest.
Do not reuse a success from an earlier source revision, a hosted build,
or a different package as proof of a native check.

For example, here is a synthetic handoff for a desktop package. A hosted
build passing is not a Windows client package receipt. An installer exiting
successfully, the first window appearing, a demonstrated ready editor,
and the editor closing normally are separate observations. A splash or
first render is not necessarily readiness; select a project-specific
readiness observation and inspect its raw evidence before pinning it.
The six example observations are not a universal checklist.

```powershell
$fixture = Join-Path (Get-Location).Path 'fixtures/testing/toolbox-status-replay/release-milestones.json'
$digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $fixture).Hash.ToLowerInvariant()
$names = @('hosted-ci','hosted-stage','installer-exit','first-window','editor-ready','clean-close')
$pins = @(('2'*64),('3'*64),('4'*64),('5'*64),('6'*64),('7'*64))
$argsForReplay = @()
for ($i = 0; $i -lt $names.Count; $i++) {
    $argsForReplay += @('--required-milestone', $names[$i])
    $argsForReplay += @('--reviewed-milestone', ('1:{0}:{1}' -f $names[$i], $pins[$i]))
}
python -I -B tools/testing/toolbox-status-replay.py $fixture `
  --reviewed-ledger-sha256 $digest --expected-checkout-sha256 ('a'*64) `
  --expected-source-revision ('b'*40) --expected-plan-sha256 ('c'*64) `
  --reviewed-evidence-sha256 ('1'*64) @argsForReplay
```

This checked-in ledger uses invented digests, not real release evidence.
The example returns a verified reported sequence with no authority. The
same test suite also runs incomplete hosted-only, never-ready, early-close,
stale revision, wrong receipt and restart controls.

For real reviewed records, set the header to `"schema": "local-status/v2"`.
Use the existing context fields, sequence and attempt. A new event of kind
`observe` has two additional fields: `milestone_id` and `evidence_sha256`.
It is accepted only while running, at the next required milestone, with
the independently supplied attempt-specific receipt pin. A final `verify`
still needs a separate reviewed evidence digest and all required milestones
on the same current attempt. Restart begins a fresh sequence; cancellation,
staleness and a different current checkout/revision/plan clear its coverage.

Supply 1–32 unique ordered `--required-milestone ID` arguments, in the
order set by the reviewed plan. Supply one `--reviewed-milestone ATTEMPT:ID:SHA256`
argument for every recorded observation (including prior attempts), not
for future or absent observations. The digest must independently identify
the correct receipt for that particular attempt, context and milestone.
Pins and evidence digests cannot be reused between milestones or as the
generic verification/decision evidence. The tool refuses an unused,
duplicate, missing, foreign or wrong pin; an observation out of order
or a verification before the entire sequence is complete also refuses.
Limits on events and input file size remain unchanged.

The v2 output includes `required_milestones`, `observed_milestones` and
`milestones_complete`. Exit 0 means the displayed current attempt has
all required observations in order **and** a reviewed final verification
digest; exit 1 means stale or not verified, including a well-formed running,
blocked or cancelled sequence; exit 2 means invalid input, pins, order or
history. A complete observation sequence without the final verification
event still exits 1. V1 keeps its previous exit and output semantics.

Use [review coverage](TOOLBOX-CHECK-PLAN.md#record-review-coverage-for-the-same-saved-change)
for changed-file review on the exact source, then the selected real checks
and [release-evidence](TOOLBOX-RELEASE-EVIDENCE.md) to match actual staged
artifact and receipt bytes. Replay only the independently reviewed status
history. Neither coverage, replay nor digest matching proves execution,
authenticates an environment, makes an arbitrary application ready, or
replaces the project's mandatory native and release tests.
