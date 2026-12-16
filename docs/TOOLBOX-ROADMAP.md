# Toolbox roadmap

Use the [plan status](TOOLBOX-PLAN-STATUS.md) for installed capabilities.
Advance the first independent item that has a safe, repeatable test.
Use synthetic files for shared checks. Keep project release requirements
and publication separate. Do not add a new service only to make a demo.

| Phase | Work and completion check |
| --- | --- |
| Approved sandbox handoff | Run one approved candidate. Verify a passing change, a wrong result, a stale approval, and guest cleanup without editing the source. Keep a small receipt. |
| Interrupted queue checks | Report whether the lease refers to the exact Windows process. Test a live worker, a different start time, and an unknown lease. Do not delete a lease without safe recovery evidence. |
| Private audit maintenance | Inventory finished and incomplete records without reading prompts. Preview eligible retention only. Protect recent, active, malformed, and unknown entries. |
| [Project adoption](TOOLBOX-PROJECT-ADOPTION.md) | Make a read-only report of which active repositories have the Toolbox handoff rules and a useful repeatable check. Test one opted-in project from a separate work area. Do not change work that another agent owns. |
| [Release evidence continuity](TOOLBOX-RELEASE-EVIDENCE.md) | Bind the output of a reviewed build to test and package hashes in a single local record. Refuse a changed or missing file. Do not upload or publish anything. |
| [Storage and restart checks](TOOLBOX-CACHE-INSPECT.md) | Inventory the cache and preview audit retention. A [synthetic restart test](TOOLBOX-QUEUE.md#restart-a-reviewed-read-only-queue) checks an interrupted process, a newly approved run, and stale inputs. No tool removes old leases or evidence. |
| Routine use review | Use Toolbox for a real, scoped task. Measure how much input it avoids and which checks it actually saved. Fix repeatable friction. Do not infer token costs or fix rates from successful process exits. |
| [Queue review before approval](TOOLBOX-QUEUE.md#run-an-approved-toolbox-check-queue) | Show the check type and relative file path for each stage. Use only validated inputs. Do not show file contents or option values. Verify that preview and run use the same approval hash, and that changed inputs still prevent the run. |

Use the linked checks to confirm each phase. For routine use, record
which checks ran and which results came from the cache. Leave unrelated
projects and production credentials unchanged.
