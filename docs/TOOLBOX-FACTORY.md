# Software Factory V1: reviewed local queue handoff

Factory joins one Workstream assignment graph, exact saved Git checkout and
current reviewed Toolbox route identities into a compact operator handoff.
It **does not run a queue**, acquire a machine/resource lease, start a model,
launch a VM, compile, package or publish. Plans, receipts and approval files
belong outside the public repository. Use Windows 11, a trusted local Git
checkout, Python 3.11+ and the reviewed Toolbox contract installation.
A reviewer must establish the manifest, checkout and executable provenance
before use. Factory does not make an arbitrary untrusted repository or
self-declared executable safe. It requires the independently supplied exact
definition-file SHA before launching even an inspection process; a matching
hash is byte consistency, not authenticity.

## Why operator approval stays separate

The current Toolbox broker classifies `queue` as a can-mutate route. With no
`--apply`, the actual broker returns its own plan-only message and does not
invoke the queue; with `--apply` and no genuine interactive terminal it refuses
with exit 3. The queue has a separate inner preview and approval hash. Factory
never sends `--apply` or `queue` to the broker; it emits the exact arguments for
an operator to use in their normal interactive terminal. Do not simulate an
interactive terminal or bypass the dispatcher using a directly invoked script.
An opt-in, independently reviewed future broker route allowing *only* a queue
preview (`--show-checks`, no execution/approval), if needed, belongs in the
broker's existing safety contract and must have its own review and negative
fixtures. V1 does not introduce that capability or modify installed pins.

## Local definition and workflow

Use a new isolated clean checkout at its exact full commit and tree. Keep the
private `factory.json`, Workstream assignment and queue definition outside the
checkout and a new empty private state directory outside both. Workstream's
existing `workstream-plan/v1` graph is the canonical owner/dependency declaration;
V1 accepts one root task with no writes, dependencies or evidence consumption.
Other tasks remain handoffs, not executed or completed. Review their actual
predecessors and gates separately. Existing worker manifests and selected input
files must be tracked ordinary files in the checkout. The queue's own graph has
one to eight fixed read-only checks and a bounded expiry; see the existing
[queue contract](TOOLBOX-QUEUE.md) and its worker manifest rules.

The closed factory definition has these fields (placeholders, not a runnable
or reviewed manifest):

```json
{
  "schema":"software-factory/v1",
  "root":"<absolute clean checkout>",
  "revision":"<full HEAD SHA>",
  "tree":"<full HEAD tree SHA>",
  "workstream":"<absolute private Workstream JSON>",
  "queue":"<absolute private queue JSON>",
  "state_dir":"<absolute new empty private state directory>",
  "owner_task":"<read-only root task ID>",
  "pins":{
    "pwsh":{"path":"<reviewed pwsh.exe>","sha256":"<SHA>"},
    "toolbox":{"path":"<reviewed Toolbox.ps1>","sha256":"<SHA>"},
    "broker":[{"path":"<reviewed broker member>","sha256":"<SHA>"}],
    "routes":{
      "workstream":{"path":"<pinned route>","sha256":"<SHA>"},
      "queue":{"path":"<pinned route>","sha256":"<SHA>"},
      "git":{"path":"<pinned git.exe>","sha256":"<SHA>"}
    }
  }
}
```

`broker` must contain the current 16 contract files (dispatcher, configuration,
safety JSON, 11 Python modules and two compatibility PowerShell scripts), all
in one versioned directory selected by the pinned launcher. See the exact
file allowlist in `check_pins`. The installed broker's own `verify-pins` and
`path` output must match the reviewed routes; review the file bytes/pins
independently. Do not generate a new approval solely from the candidate's
self-reported hashes. A documented installed Git hardlink is allowed only for
the reviewed `git.exe` route, whose actual path and content hash are checked.
Other files must be ordinary non-reparse, single-link files on a fixed local
drive. The coordinator is not a sandbox or protection against a concurrent
malicious same-user writer. Its Git inspection removes inherited Git environment
overrides, disables global/system Git config for the child, and refuses configured
local/worktree includes, filters, hooksPath, fsmonitor and external diff/merge
commands before status. This is a conservative supported-config boundary, not an
exhaustive Git execution/security audit; use only a known trusted checkout.

Run from the aitools checkout:

```powershell
python -I -B tools/testing/toolbox-factory.py <factory.json> `
  --reviewed-definition-sha256 <independently-reviewed-definition-file-SHA>
```

This produces `pending-operator-preview`, exact source/owner/route data and
`next_operator_command` as an argument array. Review, don't blindly evaluate
that array. In a genuine interactive PowerShell session, run the emitted
command, using the normal Toolbox confirmation prompt. Its *inner* queue
preview includes its exact `plan_sha256` and `--show-checks` paths; save the
actual stdout JSON and exit immediately after the command. Preserve interactive
stdin and stderr, and let the normal prompt be visible; if the broker refuses,
stop. A plan-only outer message is not the inner preview. Store UTF-8 JSON, not
PowerShell's UTF-16 redirection output. The following pattern is illustrative;
use the exact emitted reviewed arguments (never evaluate arbitrary text):

```powershell
$raw = & $toolbox --apply queue $queue --root $checkout --state-dir $state --show-checks
$actualExit = $LASTEXITCODE
$raw | Set-Content -LiteralPath $newPrivateStdout -Encoding utf8NoBOM
```

Have the reviewer inspect the actual command, original exit, pins, expiry and
input paths. Record a sibling `factory-preview-review/v1` JSON with exactly
`schema`, `classification: "operator-reported"`, `definition_sha256` from the
factory plan, `owner`, exact `command` array, `original_exit: 0` and `stdout:
{file, sha256}`. `stdout.file` is the simple sibling filename. The reviewer
separately supplies the review file's SHA-256. No automatic review is minted.

```powershell
python -I -B tools/testing/toolbox-factory.py <factory.json> `
  --reviewed-definition-sha256 <independently-reviewed-definition-file-SHA> `
  --preview-review <review.json> --reviewed-preview-sha256 <independently-reviewed-SHA>
```

The exact matching preview now yields `pending-operator-execution`. It binds
owner, assignment, source, reviewed pins/definitions, raw preview review,
queue plan digest, expiry, output directory and reviewed input paths. It is
not itself approval to run. Save the exact factory plan JSON & review the
printed `next_operator_command` (normal interactive queue invocation with
`--execute --approve-sha256 <inner-queue-plan-SHA>`).

Run that command only once in the agreed private output directory, with the
normal broker approval and inner queue approval. Save actual stdout and the
original exit separately. Do not rerun just because a result is missing. If
interrupted, preserve existing state and use the queue's documented
`--inspect-lease`/owner reconciliation; no second state directory for the same
unresolved task. Factory does not signal PIDs, reserve resources, clear leases,
resume automatically or delete anything.

For each completed attempt, the independent reviewer records a sibling
`factory-execution-review/v1` JSON containing exactly `schema`,
`classification: "operator-reported"`, `factory_plan_sha256`, `owner`, exact
`command`, `original_exit`, `stdout: {file, sha256}`, and `receipt_sha256`
(SHA-256 of the original named queue receipt, null for refusal). Retain actual
operator evidence. The reviewer supplies both the saved plan **file** SHA and
the execution-review **file** SHA separately; a candidate's self-declared
SHA is not reviewer authorization.

```powershell
python -I -B tools/testing/toolbox-factory.py --status <saved-plan.json> `
  --reviewed-plan-sha256 <plan-file-SHA> --execution-review <execution-review.json> `
  --reviewed-execution-sha256 <review-file-SHA>
```

Without execution review, status is pending or blocked for an unreconciled
state directory; it does not assume a completed receipt. With exact evidence,
Factory checks original exit, owner, command, raw stdout, original queue
receipt SHA, exact stage order/dependency verdicts and the absence of a
remaining queue lease. It verifies *reviewed bytes and declared scope*, not
execution authenticity, tool provenance, physical worker identity, resource
reservation, current source state after the historical run, or release quality.
The operator separately verifies actual execution and candidate identity.
`synthetic` evaluation fixtures always report `synthetic-*`, never live pass.

Exit 0 means pending plan/status or successful reconciliation of an
operator-reported queue pass (`status: operator-reported-passed` with
`queue_status: passed`); it is **not** independent gate success. Operator-reported
failure/stale/refusal states are likewise explicitly prefixed; no ordinary
`passed` top-level status is emitted. Exit 1 means a held, failed, synthetic or blocked
result; exit 2 means invalid/refused evidence. An outer broker exit 3 is
preserved as `blocked-operator-approval`, not a queue run. `skipped`, `stale`,
failed and blocked stages cannot satisfy another product or release gate.

## Synthetic example and limits

Copy `fixtures/testing/toolbox-factory/{sample.py,message.txt,parse.json,text.json}`
into a new synthetic Git checkout, commit only those inert inputs, and record
its exact commit/tree. The worker queue uses `parse.json` then `text.json` with
an explicit dependency, the owner's read-only Workstream task, and a separate
unrun review task. The example harness constructs fabricated queue observations
only to exercise the parser and determination logic:

```powershell
python -I -B harnesses/testing/test_toolbox_factory.py -v
```

No project code is executed. This does not qualify a real queue run, native
installer, GPU, Android device, VM, full build or release. Use the existing
GateRunner, GroundControl, DevHeadroom, FieldVerify, TestFoundry and
ReleaseGuard for those exact applicable gates; no automatic publication.
