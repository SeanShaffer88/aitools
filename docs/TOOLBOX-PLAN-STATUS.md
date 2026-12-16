# Toolbox plan status

The Toolbox is an offline-first workbench. Its safe default is to plan,
inspect, and collect evidence. It does not publish a project, apply draft
patches to the original working tree, or give a model a general command
runner.

Use [tool selection](TOOL-SELECTION.md) to choose a command and the
[change log](CHANGELOG.md) to see what changed.

| Planned work | Where to find it |
| --- | --- |
| Daily launcher, tool pins, and a no-upload rehearsal | [Daily guide](TOOLBOX-DAILY.md) |
| Context limits, logs, routing, and cache | [Context slicing](CTXSLICE.md) |
| Safe proposals, release previews, failure reduction, and audit | [Run controls](TOOLBOX-RUN-CONTROLS.md) |
| Separate branches and draft pull request notes | [Git task areas](TOOLBOX-GIT-TASK.md) |
| Parallel workers and cached read-only checks | [Workers](TOOLBOX-WORKERS.md) and [queue](TOOLBOX-QUEUE.md) |
| Project check routing | [Check planner](TOOLBOX-CHECK-PLAN.md) |
| Local AI draft and isolated candidate checks | [Draft review](TOOLBOX-DRAFT-REVIEW.md) and [candidate checks](TOOLBOX-CANDIDATE-CHECK.md) |
| Portable package evidence | [PortableProof and sandbox](TOOLBOX-PORTABLE-PROOF.md) |
| Trusted Windows jobs with time and resource limits | [Windows limits](TOOLBOX-WINDOWS-CAPS.md) |
| Credential isolation and scoped providers | [Secrets](TOOLBOX-SECRETS.md) |
| Local custom check definitions | [Recipes](TOOLBOX-PLUGINS.md) |
| Audited outcomes and reviewed fix rates | [Metrics](TOOLBOX-METRICS.md) |

The DevTools local MCP remains the read-only route for its project setup
and reference catalog. No new open command or file tool is added to that
server. Use the pinned Toolbox command line for execution. The
[MCP design](TOOLBOX-MCP-DESIGN.md) covers a possible read-only lookup
interface. The [local pilot](TOOLBOX-MCP-PILOT.md) is opt-in. It does not enable any client connection.

The scope limits are part of the design. A planned release is not a
publication. A passing syntax check is not a complete build. A reviewed
success receipt is not an automatically measured fix. Separate project
tests, credentials, and release authorization still apply.

See the [current roadmap](TOOLBOX-ROADMAP.md) and the [verified sandbox handoff](TOOLBOX-CANDIDATE-RUN.md) for the next work.

Check [saved release evidence](TOOLBOX-RELEASE-EVIDENCE.md) and [worker cache records](TOOLBOX-CACHE-INSPECT.md) before reusing either.
