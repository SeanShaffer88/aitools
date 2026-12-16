# Select a Toolbox command

Start with the [quick start](CHATGPT-QUICKSTART.md). Find the command
that answers the question you have now. A later command does not make
an earlier check pass.

## Decide in this order

1. **Is the workbench ready?** Use [ready](TOOLBOX-DAILY.md).
   Use **status** only to find registered paths. Readiness is not a test
   result. [Plan status](TOOLBOX-PLAN-STATUS.md) is a document, not a command.
2. **Which tests apply to this committed change?** Use
   [check-plan](TOOLBOX-CHECK-PLAN.md). Keep all required checks. To run
   reviewed project commands, use the [GateRunner gate](LOCAL-TOOLBOX.md).
3. **Do you need one bounded set of text or syntax checks?** Use
   [workers](TOOLBOX-WORKERS.md). Use [queue](TOOLBOX-QUEUE.md) only when
   stages depend on one another or need separate receipts. Do not wrap
   one quick check in a queue.
4. **Do you need to review a proposed edit?** Use
   [patch-check](TOOLBOX-WORKERS.md#review-a-text-patch) to locate an
   existing patch. Use [run-plan](TOOLBOX-RUN-CONTROLS.md#check-a-simple-change)
   for an explicit replacement recipe and its in-memory checks. Use
   [candidate-run](TOOLBOX-CANDIDATE-RUN.md) only for a supported, approved
   check in a separate environment. A proposal is not an applied edit.
5. **Do you need release evidence?** Use
   [release-plan](TOOLBOX-RUN-CONTROLS.md#preview-a-full-release) to list
   steps before work starts. Use [release-evidence](TOOLBOX-RELEASE-EVIDENCE.md)
   to compare the saved approval and existing package bytes. Neither
   publishes. Use [PortableProfiles via portable-check](LOCAL-TOOLBOX.md)
   to check launcher settings, and [PortableProof](TOOLBOX-PORTABLE-PROOF.md)
   to compare file observations before and after a separate test.
6. **Do you need to explain an old result?** Use
   [cache-inspect](TOOLBOX-CACHE-INSPECT.md) to inventory reusable records
   or [metrics](TOOLBOX-METRICS.md) to summarize reviewed results.
   Neither can make a skipped check pass.

## Overlap review

| Commands | Shared purpose | Why they stay separate |
| --- | --- | --- |
| status, ready, check-plan, plan status | Start a task | They answer four different questions: what is registered, what is ready, what to test, and what the Toolbox supports. |
| workers, queue, run-plan | Check small inputs without modifying originals | Workers use one job list. Queue uses dependencies and read-only manifests. Run-plan evaluates exact replacements in memory. Merging these commands now would hide different approval and output rules. |
| patch-check, draft-review, candidate-run | Review a change | Patch-check only locates edits. [Draft review](TOOLBOX-DRAFT-REVIEW.md) can make one approved local model request and inspect its proposal. Candidate-run verifies a reviewed change through a pinned environment. |
| release-plan, release-evidence, publish-check | Prepare a release | The first plans. The second ties existing evidence to reviewed bytes. The third checks explicit staged files. None grants permission to publish. |
| cache-inspect, audit-retention, metrics | Review past work | The cache concerns reuse. [Retention](TOOLBOX-AUDIT-RETENTION.md) concerns audit files that might be eligible for cleanup. Metrics counts reviewed outcomes. None deletes records. |

Keep these as distinct commands with one way to find them. If two commands
later use the same inputs, permissions, side effects, and outputs, test
equivalence and preserve the old name for existing scripts before
consolidating. Do not consolidate just because the names sound similar.
