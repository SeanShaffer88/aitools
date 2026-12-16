# Run an approved Toolbox check queue

A queue can run fixed file checks without a model, a shell, or project
code. Each stage names a worker manifest inside one project. Each stage
can use up to four read-only workers. A stage waits for its dependencies.
If a required stage fails, dependent stages do not run. Independent
stages can still complete.

Make a private JSON queue with schema 1. Give it a UTC expiry within
24 hours, and one to eight stages. Each stage has an id, a relative
manifest path, a list of stage ids in needs, and estimate_seconds from
1 to 60. A stage can only use literal text checks or Python syntax
checks. It cannot request proposals or arbitrary commands.

    python -B tools/testing/toolbox-queue.py queue.json --root <project> --state-dir <private-folder>

Add `--show-checks` to the preview to list each stage's check types and
file paths relative to the project. For example, a stage can show
`{"kind":"python-parse","file":"sample.py"}`. The list does not show
file contents or text that a check looks for. To review those details,
read the worker manifests in the project. Keep the preview private if
the file names are private.

Review the stage order, inputs, and plan hash. Remove `--show-checks`,
then add --execute and --approve-sha256 with the exact hash.
The approval covers the graph, expiry, project, tool and worker hashes,
and current input bytes. The display option does not change the plan
hash, the default preview, or the result of a run. A changed or expired
plan does not start a job.

Use --cache-dir with a separate private folder to reuse matching
deterministic passes. A changed input invalidates the queue approval.
The worker cache does not skip a failing, missing, or changed check.
The queue also checks the input hashes again after it runs.

One queue can run at a time per state folder. A failed launch leaves
an existing queue lease alone. If a process stops without cleaning up
its lease, leave the lease in place for review. A process check alone
does not authorize removal. The receipt contains only check results and
times. The original files stay unchanged. The queue does not create
scheduled tasks or decide which new job to approve.

## Inspect an existing lease

Run `python -B tools/testing/toolbox-queue.py --inspect-lease --state-dir STATE`
with the absolute path to the private state directory. The command does not
run a queue or remove, rename, or change a lease.

For a new Windows lease, the tool compares the saved process ID and exact
Windows process creation time with one open process handle. A different
creation time means the current process does not match the recorded owner.
A missing process, a partial write, an older lease without an identity, a
denied process query, or a result from a different machine cannot establish
that it is safe to remove the lease. Results are observations, not removal
permissions. Treat the reported match as local to this private state directory;
do not inspect copied state as if it were live.

If you cannot establish exclusive access outside the tool, leave the lease
in place. For unrelated new work, use a separate private state directory.
Do not start a second copy of the same task in another directory while the
original might still be active. Review the previous work and its receipts
before you schedule the task again.

## Restart a reviewed read-only queue

First confirm that the original job has stopped. Keep the old state
directory and its receipts. Use a new private state directory. Review
the new plan and approve its new hash. The old hash does not cover the
new directory. You can use the same separate private cache. It can reuse
a completed check if its inputs still match. The new run writes its own
receipt. It does not treat the interrupted run as complete.

Run the synthetic test from the aitools root:

    python -B harnesses/testing/test_toolbox_queue.py -v

The fixture runs a Python syntax check, then stops its own test process
before a dependent text check. It checks that a second run is refused
while the owner is active and after it stops. On Windows, it checks the
owner's process identity. On other systems, the identity stays unknown.
After it starts a newly approved run, it confirms that only the syntax
result comes from the cache. A later file change makes approval stale.
The old lease, the completed receipt, and the original source stay
unchanged by the queue.

This test does not simulate power loss, a second machine, or every point
at which a process can stop. It does not test lease removal, automatic
recovery, or deletion of cache entries.
