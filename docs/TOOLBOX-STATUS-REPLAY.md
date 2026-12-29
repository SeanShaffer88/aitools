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
