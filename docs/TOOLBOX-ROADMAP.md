# Toolbox roadmap

Use the [plan status](TOOLBOX-PLAN-STATUS.md) for installed capabilities.
The eight phases below passed their completion checks. The scope and
limits are in the verification table.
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

## Verification

| Phase | Result | Limit |
| --- | --- | --- |
| [Approved sandbox handoff](TOOLBOX-CANDIDATE-RUN.md) | Windows ran a reviewed Python output check in the sandbox. It accepted the correct output, rejected different output and stale approval, and checked cleanup. | The original stayed unchanged. The check does not prove arbitrary build behavior. |
| [Interrupted queue checks](TOOLBOX-QUEUE.md#restart-a-reviewed-read-only-queue) | A Windows fixture checked the live owner, a different process start time, and an unknown owner. An interrupted run kept its old lease. A newly approved run reused only the completed check. | No lease removal, remote owner proof, or power-loss test. |
| [Private audit maintenance](TOOLBOX-AUDIT-RETENTION.md) | A Windows read-only plan selected one eligible old record and protected six others, including incomplete runs, recent records, and unknown or invalid entries. The fixture blocked reads of the prompt. | No prompt contents were read. No audit file was changed or removed. The tool does not decide who owns an incomplete run. |
| [Project adoption](TOOLBOX-PROJECT-ADOPTION.md) | The approved remote repositories had the shared handoff rules. Both exact PortableProfiles 1.0.0 examples passed in a separate work area. | The local and remote versions can differ. No live checkout update, native launcher, or USB check. |
| [Release evidence continuity](TOOLBOX-RELEASE-EVIDENCE.md) | The reviewed GateRunner 0.1.3 wheel and source archive matched their saved evidence. A change to the evidence was refused. | The check does not publish a release or waive a required test. |
| [Storage and restart checks](TOOLBOX-CACHE-INSPECT.md) | The cache inventory distinguished current, stale, corrupt, and unknown entries. The queue interruption fixture preserved its old state and refused stale approval. | All maintenance tools are read-only. A stale cache result can still belong to another job. |
| [Routine use review](CTXSLICE.md) | PublishPilot ran two syntax checks once. Five identical repeats reused both results. A separate context check selected one function from the same source: 780 UTF-8 bytes instead of a 26,169-byte file. | No project test suite or model ran during these measurements. Byte counts are not billed tokens. |
| [Queue review before approval](TOOLBOX-QUEUE.md#run-an-approved-toolbox-check-queue) | The installed Windows launcher showed check types and relative paths. Preview and run used the same approval hash. A changed file stopped the queue before it wrote state. | The preview does not show contents or run checks. |

This closes the eight phases above. It does not authorize automatic
cleanup, project publication, or removal of any project release check.

## Delivered: code maps, skills, and model routing

These four items have a source implementation. See the verification
results below for the checks and their limits.

1. **Local code map ([Graphify](https://github.com/Graphify-Labs/graphify)).**
   Try the existing tool on one approved repository in a separate work area
   before building a new index. Connect useful results to `ctxslice` and the
   test planner. A pilot must show where a function is defined, what calls
   it, and which checks it suggests. Verify the results against known source
   lines and Git changes. Mark unknown links as unknown. Do not omit
   required tests. Keep the first pass offline and read-only.
2. **Smallest complete change ([Ponytail](https://github.com/DietrichGebert/ponytail)).**
   Check existing tools and code before adding a new dependency or helper.
   Use the smallest change that meets the full request. Keep validation,
   error handling, security, accessibility, and required tests. Use a
   sample task to verify that the skill recommends reuse and does not
   remove a required check.
3. **Portable skill files ([Agent Skills](https://github.com/agentskills/agentskills)).**
   Use the standard `SKILL.md` format for repeatable build, test, and release
   steps. Test a sample skill in a compatible client. Document what each
   client supports. Review outside skills before enabling them. A skill
   file must not grant permission, run an installer, or publish a release.
4. **Local-first routing ([OmniRoute](https://github.com/cheaper-inference/OmniRoute/wiki/user-guide)).**
   Extend `ctxroute` to explain its recommendation: use a script for a
   repeatable task, Ollama for a small task that needs a model, or an
   approved cloud model when more judgment is necessary. Test all three
   decisions and the case where no route is available. Keep the first
   version in preview mode. Any later cloud route needs an approved
   provider, project data rules, a cost limit, and no silent fallback.
   This does not change the model in an active ChatGPT conversation.

### Verification of the four additions

| Item | Evidence | Limit |
| --- | --- | --- |
| [Local code map](TOOLBOX-CODE-MAP.md) | The Windows pilot checked the definition, its direct caller, a missing name, the bounded context slice, and the saved Git check plan. The two input files did not change. | The map missed an indirect test. The independent planner kept the required release check. This does not prove full call coverage. |
| [Smallest complete change](../templates/prompts/smallest-complete-change/SKILL.md) | A local model reused the existing helper in a synthetic launch task. Valid, out-of-range, and malformed inputs behaved as expected. | The response did not follow the requested single-line format. No model output was applied to a project. |
| [Portable skill files](TOOLBOX-CODE-MAP.md#use-a-portable-skill) | The format validator accepted both files. The Skills CLI found both in a list-only check. | No global installation. This does not prove compatibility with every client. |
| [Local-first routing](CTXSLICE.md) | Seven tests checked script, local model, reviewed cloud, no route, and packet validation. The preview sent nothing and did not modify the packet. | No provider is configured by the preview. No model is called or changed. |
