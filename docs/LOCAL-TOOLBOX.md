# Local Toolbox CLI

Use this entry point to find installed tools and run reviewed project checks
without clicking through a menu. It requires Python 3.11 or later.

Copy the [catalog example](../fixtures/testing/local-toolbox/catalog.example.json)
and substitute your own absolute paths. Put it outside the checkout. Use only a
catalog you control. Registry entries do not give other users permission to run
the programs. The tool does not install or update software.

    python tools/testing/local-toolbox.py --config catalog.json status
    python tools/testing/local-toolbox.py --config catalog.json path gaterunner
    python tools/testing/local-toolbox.py --config catalog.json headroom build
    python tools/testing/local-toolbox.py --config catalog.json gate fixtures/testing/local-toolbox/gate.toml
    python tools/testing/local-toolbox.py --config catalog.json handoff request.json

Use the gate preview and review the gate, its checkout, scripts, and
dependencies before running it. The preview prints the gate file SHA-256 to
stderr. To run that reviewed gate, add `--approve-sha256 SHA256` with the
reviewed value. Run only in checkouts you trust. The hash checks the gate file
at launch; it does not pin the checkout, prevent a concurrent local file
change, or make gate commands safe. GateRunner controls child execution.
A failing gate stays a failure. Neither the status inventory nor a resource
preflight checks daemon, device, worker, or release readiness.

Handoff is a plan unless you add `--run`. See [Local Helper Handoff](LOCAL-HELPER-HANDOFF.md)
for the supported offline checks and their limits. This launcher does not
start a background process, accept arbitrary commands, or publish releases.
Inventory exit 1 means a registered file is missing. Invalid catalog, tool or
gate input exits 2. Child check exit codes are passed through.

If you are not sure which tool applies, use the
[ChatGPT Toolbox quick start](CHATGPT-QUICKSTART.md).

## Project-agent handoff

When a request needs a project check, hand off the smallest repeatable step:

1. Name the checkout, source revision or dirty state, and exact fixture.
2. Name the required check and its success condition. Use `status` to find
   installed tools. Before a large job, run the relevant headroom preflight.
3. Use `gate` for a reviewed GateRunner gate, `publish-check` for explicit
   files before publication, `portable-check` for a launcher profile, or
   `handoff` for the two supported offline evidence requests.
4. Return the result, source revision, command, exit status, evidence
   location, and any required check you could not run. Do not return
   credentials or private raw logs.

Use project-pinned versions where required. If the workbench is unavailable,
use the project's native commands or mark the check Not Run. Plan or evidence
checks do not install a package, launch a device, verify GitHub readback,
or authorize a release. Do not start extra services to run an offline check.

With the matching stable helpers configured:

    python tools/testing/local-toolbox.py --config catalog.json publish-check --root release README.md CHANGELOG.md
    python tools/testing/local-toolbox.py --config catalog.json portable-check profile.json --root package --strict

Use absolute paths when invoking a helper from another checkout. Publishing
preflight takes 1 to 64 explicitly selected files under the given root; it
does not contact GitHub or create a manifest. The profile check does not run
the launcher or change the profile. Add `--strict` to fail on warnings. These
commands pass through the helper's JSON and exit status.

Run the synthetic offline tests:

    python -B harnesses/testing/test_local_toolbox.py

Before forwarding code or logs to a model, use [ctxslice](CTXSLICE.md) to build a bounded packet. Use ctxroute to plan which tier should handle it. The planner sends nothing.

Use the [local code map and portable skills](TOOLBOX-CODE-MAP.md) to check callers, select only the necessary context, and keep required project checks.

Use [Toolbox run controls](TOOLBOX-RUN-CONTROLS.md) for dry runs, checked proposals, tool pins, and local audit records.

Use [Git task work areas](TOOLBOX-GIT-TASK.md) to preview and start a separate local task and prepare review notes.

Use [separate Toolbox workers](TOOLBOX-WORKERS.md) to run small checks, reuse approved results, and review text patches without editing the project.

Use [local draft review](TOOLBOX-DRAFT-REVIEW.md) to plan one local AI draft and check it in a clean Git work area without applying the patch.

Use [the Toolbox check planner](TOOLBOX-CHECK-PLAN.md) to select checks from saved Git changes without starting tests.

Use [PortableProof and the sandbox test fixture](TOOLBOX-PORTABLE-PROOF.md) to record portable file changes and check the Linux build boundary.
Use [candidate syntax staging](TOOLBOX-CANDIDATE-CHECK.md) to prepare one reviewed Python change for a sandbox check.

Use the [daily start guide](TOOLBOX-DAILY.md) for the ready check, build resources, and a sample with no publication.

See the [Toolbox plan status](TOOLBOX-PLAN-STATUS.md) for the queue, resource limits, recipes, credential rules, and metrics.

## Check Windows memory before a heavy job

    & 'E:\DevTools\Toolbox.ps1' headroom memory --text
    & 'E:\DevTools\Toolbox.ps1' headroom memory --min-ram-mib 4096 --min-commit-mib 4096
    & 'E:\DevTools\Toolbox.ps1' headroom gpu --text

The first command shows available physical RAM and how much memory Windows can
still commit before its current limit. These are different values. The second
command emits JSON and compares each value to an example floor. Choose floors
for your own job. Do not add the two capacities together.

Exit 0 means the sample was read and any supplied floors were met. Exit 1 means
a floor was not met or the sample was unavailable. Exit 2 means invalid input.
The normal Dev Headroom profiles and their output do not change. The Windows
memory command also shows the GPU snapshot. Its exit code still depends on RAM
and commit only. Use the GPU-only command for a separate result: exit 0 means
Windows reported dedicated use for each discovered hardware adapter; exit 1
means some or all dedicated-use values are unknown.

Each GPU row shows Windows-reported dedicated capacity, dedicated bytes in use,
and shared bytes in use. The two use values cover the adapter, not one process.
Do not add shared system memory to dedicated capacity or subtract use from
capacity to predict what an app can allocate. App workload budget is unknown.
A missing driver counter, unmatched adapter ID, or ambiguous linked adapter
leaves that use value unknown. The check is for Windows 11 x64.

The check does not reserve memory, start a VM or a model, stop apps, change
the page file, or replace a workload's own resource check. It uses the
[Windows system memory counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-performance_information).


GPU capacity comes from [DXGI adapter descriptions](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_adapter_desc1).
Usage comes from the Windows GPU Adapter Memory counters via
[PDH](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetformattedcounterarrayw).
The command reads a single snapshot. The values can change immediately.

## Utility release qualification examples

Use the exact extracted release package for a smoke test. Check that its
public download matches the tested bytes. A matching checksum does not prove
that the package runs or that the publisher signed it.

| Release | Check to reuse | What it did not prove |
| --- | --- | --- |
| [AgentBench 1.0.1](https://github.com/SeanShaffer88/AgentBench/releases/tag/v1.0.1) | Exercise success and timeout with a synthetic stdio server in both the Windows CLI and Tk interface. | External providers and descendant processes were not exercised. |
| [ForgeBox 1.1.0](https://github.com/SeanShaffer88/ForgeBox/releases/tag/v1.1.0) | Preview the exact arguments and working folder for one real target without starting it. Launch a separate harmless help command from the extracted package. | This did not verify every catalog entry. |
| [MakeForge 1.0.1](https://github.com/SeanShaffer88/MakeForge/releases/tag/v1.0.1) | Install the shipped wheel offline in a fresh environment. Build the generated C++ project with Visual Studio 2022, run CTest, and test the generated Rust project with offline Cargo. Build each package format in its own process to prevent a build hook's directory changes from carrying over. | This did not test a setup installer or establish reproducibility. |
| [DiskMount 1.1.0](https://github.com/SeanShaffer88/DiskMount/releases/tag/v1.1.0) | Match scripts generated by the shipped wheel with the exact files tested in a Windows 11 VM. Use a synthetic VHD: read-only attach without a drive letter, refuse duplicate attach, detach the exact VHD, and compare its hash before and after. | No live Linux or macOS mount test was run. |
| [RNotepad 1.0.0](https://github.com/SeanShaffer88/RNotepad/releases/tag/v1.0.0) | Run recovery checks from the exact portable ZIP in a clean Windows 11 x64 VM without a separately installed C++ runtime. An early build passed on a development host but failed there due to a missing runtime DLL; the corrected static build passed. | The ZIP was unsigned, and real power loss was not tested. |

### Qualify rollback separately from dry run

[DebloatForge 2.0.0](https://github.com/SeanShaffer88/DebloatForge/releases/tag/v2.0.0)
passed 18 automated checks. The exact public ZIP passed the CLI dry run and
the Tk startup check. In a separate Windows 11 guest, a genuine Windows
restore point was created and verified, and an apply/undo test used only
synthetic per-user Registry keys.

For a similar tool, verify the restore point before allowing any write. A
plan shows proposed changes; it cannot prove writes or rollback. In an
isolated fixture, verify that undo restores both prior values and the absence
of values where applicable. Check that unsupported items cannot silently
turn a rejected batch into a partial apply. This release enables seven
reversible per-user settings; the other presets are plan-only. The tests did
not apply every real setting on a live PC or restore Windows from the
checkpoint.
