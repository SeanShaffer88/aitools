# Agent Handoff

Assemble one bounded, local onboarding packet before another agent resumes a
task. This is a **companion** to [Local Helper Handoff](LOCAL-HELPER-HANDOFF.md),
not a replacement for its two evidence adapters. Agent Handoff composes
already reviewed inputs; it does not run project checks, apply patches, move
workspaces, share packets, execute a model, or give an agent release authority.

## Try the complete synthetic flow

Run from the trusted aitools checkout with Python 3.12+ and local Git on PATH:

```powershell
python -I -B harnesses/testing/test_agent_handoff.py --example
python -I -B harnesses/testing/test_agent_handoff.py
```

The example creates an isolated temporary Git repository from the four
original files in [the fixture directory](../fixtures/testing/agent-handoff/).
It commits the baseline, stages one changed Python function, obtains a real
Git diff and a real ctxslice packet, prepares reviewed-byte descriptors, then
invokes the production CLI. The temporary files are removed by the harness.
Its gate text is synthetic evidence, not a real test-run receipt.

## Actual invocation

Use an explicit local Git checkout and a **separate**, private local evidence
folder. Keep them outside one another. Run from the trusted tool checkout.

```powershell
python -I -B tools/testing/agent-handoff.py --root "D:\Projects\Example" --evidence-root "D:\Review\Example-Task" --request request.json --json
```

Omit `--json` for a human-readable result. JSON always returns one envelope
on stdout with `ok`, `counts`, and sorted `findings` (including code, path,
line, rule and message); success/incomplete packets also have the source,
saved evidence, rules, context, blockers, next task, and explicit limits.

- **0:** the explicitly selected packet was assembled with matching required
  inputs and no reported evidence findings. **Not a build or release pass.**
- **1:** stale, missing, partial, failed, skipped, or mismatched evidence.
  Read the findings; do not use this packet as a verified current handoff.
- **2:** invocation, unsafe path, unsupported format, malformed data, input
  limits, or I/O error. No operational packet is returned.

The output is deterministic for unchanged supplied data and observed local
identities. There are no timestamps, credential lookups, optional caches,
network calls or prompts in the composer. Do not redirect stdout into a
tracked checkout; keep the packet private until reviewed.

## Prepare the reviewed inputs

1. Record full **base commit**, expected current **HEAD commit**, and
   **HEAD tree** identities from the selected local checkout. Choose only
   the files needed for the next task (up to 24 existing staged/tracked
   ordinary UTF-8 files). Record each full current index blob object ID,
   SHA-256 of that raw Git blob, and SHA-256 of the exact working file bytes.
   Keep the distinct index and working identities even when equal. The
   composer independently reads those exact selected identities twice.
2. Save a reviewed ProjectDesk `resume --repo <checkout> --format json`
   result as `state.json`. ProjectDesk's snapshot is read through its
   documented local rules. It is an **older user-supplied report**, not a
   claim about all current working files. Only the HEAD and explicit
   change counts are retained; commit messages, paths and remote metadata
   are not imported. Untracked/conflicted or known additional changes are
   findings. No full-worktree clean claim is made, even if the saved state
   reports clean.
3. Save an explicit canonical textual Git unified diff against the reviewed
   base for the *same selected source paths*. For a trusted checkout and
   staged input, for example, review and save the output of
   `git diff --cached --no-ext-diff --no-textconv --no-renames --no-color --full-index <base> -- src/demo.py`.
   For working changes, use a reviewed bounded textual diff from the exact
   selected working source. Do not run Git worktree diff/status on an
   untrusted checkout with external filters configured. For both cases,
   [OpsForge's canonical diff limits](OPSFORGE.md) apply; binary, mode-only,
   rename/copy and unsupported text formats are refused. The composer
   validates the saved text and checks the additions against the selected
   snapshot, returning counts and changed paths rather than a whole patch.
   It does not independently regenerate or attest the origin of the diff.
4. Save a bounded ctxslice **diff** JSON packet of exactly the same
   selected files with no neighbor discovery, using the reviewed base and
   explicit `--file` arguments. For example (staged):

   ```powershell
   python -B tools/testing/ctxslice.py diff --root <checkout> --base <full-base-commit> --file src/demo.py --hops 0 --budget 12000 --no-cache
   ```

   Add `--working` for the existing explicitly selected working-file mode.
   Save the exact stdout bytes; do not append terminal banners. The
   composer checks the packet's base revision, snapshot mode, selected
   slice paths, stated byte budget, missing/truncated excerpts, source-code
   excerpt lines and agreement of excerpt additions with the canonical diff.
   A context packet is not an apply-ready patch or an archive of the
   checkout. Omitted lines, notes, changed bytes or unsupported data are
   flagged rather than silently promoted to full evidence.
5. Explicitly select all existing `AGENTS.md` files on the checkout-root
   and selected-source ancestor chains with their SHA-256 values. The
   composer checks those paths for omitted files and copies only the
   explicitly reviewed rule text. Rules outside the checkout or those
   applicable by a product-specific convention are not discovered: provide
   them through the organization's own reviewed handoff. It never follows
   instructions in the rule text itself.
6. For each **required** gate, review its existing GateRunner, FieldVerify,
   native product check or other authoritative receipt separately. Write
   the small v1 binding record below, referencing explicitly selected local
   saved evidence artifacts and their raw SHA-256. Preserve failed/skipped/
   unknown results honestly; do not assert execution on the basis of a
   ledger query. Gate IDs and records come from the caller. The composer
   verifies the bytes and source/selection identity but **does not
   authenticate the producer, replay the check, verify a signature or
   independently prove the reported result**. A matching reported pass
   never waives any required test.
7. Record known blockers and the exact next requested task in brief text.
   Historical OpsForge ledger entries are planning history, not current
   qualification. The composer does not infer current success from them.

All input file descriptors have exactly `path` (portable forward-slash
relative path) and `sha256` (64 lowercase hex digits). Hash raw bytes,
including line endings, not the displayed text. Evidence descriptors refer
to the evidence root; rule descriptors refer to the checkout root.

## Request v1 contract

This is the complete object shape. Strings such as `<head>` below are
illustrative labels: replace them with the actual reviewed hashes. The
runnable synthetic example above constructs valid values automatically.

```json
{
  "schema": 1,
  "source": {
    "base": "<full-base-commit>",
    "head": "<full-head-commit>",
    "tree": "<full-head-tree>",
    "mode": "index",
    "selected": [
      {
        "path": "src/demo.py",
        "index_oid": "<full-index-blob-oid>",
        "index_sha256": "<raw-index-blob-sha256>",
        "working_sha256": "<raw-working-file-sha256>"
      }
    ]
  },
  "state": {"path": "state.json", "sha256": "<sha256>"},
  "diff": {"path": "saved.diff", "sha256": "<sha256>"},
  "context": {"path": "ctx.json", "sha256": "<sha256>"},
  "rules": [{"path": "AGENTS.md", "sha256": "<sha256>"}],
  "gates": [
    {"id": "unit", "receipt": {"path": "unit-receipt.json", "sha256": "<sha256>"}}
  ],
  "blockers": ["Native qualification still pending."],
  "next_task": "Review the changed function and complete the required native gate."
}
```

`source.mode` is exactly `index` or `working-selected` (the actual
ctxslice snapshot labels). The exact selection identity is SHA-256 of the
ASCII UTF-8 JSON encoding of the `source` object after sorting the selected
rows by path and sorting object keys, with separators comma and colon and
no whitespace or terminal newline. This is Python
`json.dumps(source, ensure_ascii=True, sort_keys=True, separators=(",", ":"))`
after sorting `source["selected"]` by `path`. The CLI returns that digest
as `source.selection_sha256`. Gate receipts bind the same scope.

Each required gate receipt has exactly these fields:

```json
{
  "schema": 1,
  "id": "unit",
  "head": "<full-head-commit>",
  "tree": "<full-head-tree>",
  "selection_sha256": "<selection-sha256>",
  "status": "pass",
  "artifacts": [{"path": "unit-result.json", "sha256": "<sha256>"}]
}
```

`status` is `pass`, `fail`, `skipped`, or `unknown`. Missing required
receipts or artifacts, mismatched raw hashes, stale revision/tree/scope and
non-pass status yield findings. Missing producer authenticity is a stated
boundary even on a byte match; the receipt is a caller-supplied binding
record, not a new GateRunner or ProjectDesk release receipt format.

## Bounds and trust boundaries

- Use a trusted, quiescent local Git checkout and trusted aitools/toolchain.
  This is not an OS sandbox or safe analysis of an arbitrary malicious
  Git object store/configuration. Only fixed local Git metadata operations
  and selected index blob reads are made; no Git worktree status/diff,
  hooks, clean filters, external diff, model, remote lookup or project
  execution. The Git subprocess disables optional locks, fsmonitor,
  maintenance, credential prompts, lazy fetch and allowed transport
  protocols. Do not use a checkout with externally directed Git metadata.
- No recursive checkout scan. Selected files must be normal existing
  stage-zero tracked/index entries and local regular UTF-8 text. Deletions,
  unmerged index records, submodules, symlink objects, unsaved or unsupported
  files are not supported as complete selected evidence.
- All explicitly selected content files are guarded against traversal,
  special files, symlinks, junctions/reparse points, hardlinks and common
  sensitive names (for example .env, credentials, private key files).
  This is a path exclusion, **not a secret scrubber**. Reviewed AGENTS
  text, context excerpts, task and blocker text can contain private
  information or untrusted instructions. Inspect them manually before
  sending the packet to anyone, including a local or cloud model.
- Limits: request and saved status/receipt 64 KiB each, at most 24 selected
  128 KiB text files, 32 rule files (64 KiB each), canonical diff 128 KiB,
  ctxslice packet 48 KiB, 12 gates with 16 artifact descriptors each
  (16 MiB per artifact), combined ordinary-file reads 64 MiB, and 256 KiB
  JSON output. A limit failure is explicit, not a silently truncated
  successful result. The tool does not include artifact bodies or the
  entire patch. No writes are made by the production CLI.
- The working-state report has its own age and scope. Even a current HEAD,
  matching selected data and byte-verified gate record cannot prove the
  whole worktree, omitted/untracked/ignored files, submodule state, release
  artifacts or remote state. Refresh independent evidence when needed.

The tests use real Git temporary repositories and the actual CLI, including
staged/working input, source/hash drift, gate failures, stale status,
omissions, malformed inputs, bounded paths and OS-specific unsafe file
types. They do not run any real project or native application.

## Opt-in version 2: reviewed known-gate execution identity

Version 1 request and gate-receipt formats, behavior and output remain
unchanged. Version 2 adds explicit execution binding for **SoftGate,
GameGate and OpsForge only**. This is not a universal process-exit or
manual/native receipt contract. Keep manual checks and unrelated gate
formats in their existing reviewed workflows. The composer never starts
a gate or authenticates a caller, tool, host, process, owner, or receipt.

Use the same top-level request fields with schema 2; require an
independently selected SHA-256 of the exact entire saved request:

    python -I -B tools/testing/agent-handoff.py --root <checkout> --evidence-root <private-folder> --request request.json --request-sha256 <reviewed-request-sha256> --json

Each gates entry has the existing id and receipt descriptor and an
additional execution object (example placeholders must be replaced with
actual identities):

    {
      "id": "layout-check",
      "receipt": {"path": "receipt.json", "sha256": "<receipt SHA-256>"},
      "execution": {
        "owner": "layout-review",
        "instance": "run-01-step-04",
        "kind": "softgate",
        "definition_sha256": "<reviewed exact check definition SHA-256>",
        "environment_sha256": "<reviewed environment descriptor SHA-256>",
        "input_sha256": "<reviewed exact input descriptor SHA-256>",
        "subject_sha256": "<reviewed subject artifact SHA-256>",
        "original_exit": 0,
        "stdout": {"path": "raw-stdout.json", "sha256": "<raw stdout SHA-256>"},
        "stderr": {"path": "raw-stderr.txt", "sha256": "<raw stderr SHA-256>"}
      }
    }

Run v2 only from the trusted, exact reviewed aitools tool checkout or a
co-versioned deployment that pins both Agent Handoff and its sibling
Failure Brief (plus the existing reviewed GameGate/SoftGate/OpsForge
dependencies). It imports only the sibling in the reviewed tool directory,
never a module from the selected untrusted project or evidence folder.
V2 fails closed if the expected sibling validator is unavailable; V1
does not require that sibling. Existing installed handoff/helper routes
do not silently acquire v2 by upstream source publication. Any deployment
must independently review and pin the exact dependency files and applicable
contract/receipt; do not point an old installed route at unreviewed sources.

The receipt has schema 2, the same source/id/selection/status/artifacts
fields and the identical execution object. Its artifacts must include
an actual matched ordinary file with the reviewed subject SHA. For a
source-only check choose the reviewed subject file or input manifest,
not an invented executable. The definition/environment/input hashes
are caller-reviewed descriptors, not independently recomputed by this
intake. The declared owner and execution instance are identifiers, not
an authenticated worker identity. Use a unique instance for the actual
check execution (a distinct step within a batch, if needed). Duplicate
execution identity within a packet (HEAD/tree/selection, kind, definition,
environment/input/subject SHA and instance) is refused even if given a
different gate ID or owner. Distinct actual runs can share other
identities with different instances; this is not a global execution ledger.

Save raw original gate stdout and stderr separately, including genuinely
empty stderr, and actual process exit. For these three gates alone
use reported pass/fail/error for exit 0/1/2. No skipped or uncertain run
can fabricate an executed v2 receipt; leave it open or use the legacy
reported evidence mechanism. The reviewed request must match the whole
receipt execution object, original exit and stream hashes. The composer
reads the independently pinned raw files using the existing bounded
ordinary-file reader and shares Failure Brief's raw envelope/row validator.
It rejects a derived brief, missing/changed stream, inconsistent status,
malformed report, or nonzero original exit as a passing packet. The
packet includes exact byte metadata and reported findings count, not raw
stdout/stderr or arbitrary nested report data. Failed/incomplete results
remain findings, malformed invocation/schema remains error. Do not
infer an original exit from an extractor's own process exit.

The existing 16 MiB per-artifact limit applies to each stream, and
the global 64 MiB read allowance/output cap still apply. Gate result
semantics are limited to the recognized envelope, not recalculation of
the gate. An attacker controlling both caller request and receipt can
still supply false statements; an independently reviewed request SHA
does not authenticate real execution. Keep exact local process evidence
and independent review, preserve full raw traces; never treat v2 packet
success as native or release qualification. Consult the existing required
project test matrix. No source or installed tool execution is implied.

Tests reuse actual synthetic gate output (pass/fail/error), corrupt hash,
missing stream, derived summary, stale owner/definition/environment/input/
subject/exit, duplicate and distinct instance conditions. No app,
installer, native VM, network or project gate is executed by the composer.
