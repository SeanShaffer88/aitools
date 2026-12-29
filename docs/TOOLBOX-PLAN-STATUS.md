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
| Pinned reported workstream history (source-only helper) | [Status replay](TOOLBOX-STATUS-REPLAY.md); no authority or automatic execution |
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


## Close-out checks

Use this table to distinguish a delivered feature from an untested use of it.

| Area | Delivered scope | Limit or separate work |
| --- | --- | --- |
| Windows resources | Use [the memory and build checks](LOCAL-TOOLBOX.md) before a large job. | GPU checks show reported capacity and current adapter use. The Toolbox does not change the page file or predict an app's GPU budget. |
| ChatGPT and agents | Use the [quick start](CHATGPT-QUICKSTART.md) for files to provide, and the pinned CLI for approved checks on the workbench. | The opt-in MCP pilot is lookup only. A separate opt-in local Windows route can run only Quick check. The MCP SDK check does not establish ChatGPT client support. |
| Approved parallel work | Run named checks with bounded workers. Use separate Git work areas for proposed changes. | A worker does not get general shell, release, or cleanup authority. Windows resource limits are not a file-access sandbox. |
| Safe changes and releases | Discard failed changes in a separate test area. Prepare pull request notes and preview release steps. | Do not reset the original checkout, push a branch, open a pull request, or publish from the automatic queue. |
| Synthetic evidence | Verify every tracked testing input in the [reviewed fixture scope](TOOLBOX-FIXTURE-PROVENANCE.md). | Identify output separately. Do not label a live report synthetic or change an evidence file. |
| Catalog | All 250 source entries have reviewed platform and requirement notes. Both CI runners check for missing metadata. | Source review does not prove that a tool is installed, that every option runs, or that a device is ready. |
| Local starters | Keep Godot, browser testing, Blender, mock services, and local model work separate from release checks. | Do not install an editor, download another model, or add a vector database just to fill a list. Use a project requirement and an acceptance check. |

The implementation limits apply even when a tool reports success. Keep required
project tests open until the applicable check passes against the exact files.
