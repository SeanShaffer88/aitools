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

Review the stage order, inputs, and plan hash. Add --execute and
--approve-sha256 with that exact hash to run the approved queue.
The approval covers the graph, expiry, project, tool and worker hashes,
and current input bytes. A changed or expired plan does not start a job.

Use --cache-dir with a separate private folder to reuse matching
deterministic passes. A changed input invalidates the queue approval.
The worker cache does not skip a failing, missing, or changed check.
The queue also checks the input hashes again after it runs.

One queue can run at a time per state folder. A failed launch leaves
an existing queue lease alone. If a process stops without cleaning up
its lease, verify that it is no longer running before removing that
lease. The receipt contains only check results and times. The original
files stay unchanged. The queue does not create scheduled tasks or
decide which new job to approve.
