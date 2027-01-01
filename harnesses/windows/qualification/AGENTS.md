# Scoped instructions

Read the [root instructions](../../../AGENTS.md) as well. Examples below are from the repository root.

## Installer/portable lifecycle intake (read-only)

```powershell
python -B harnesses/windows/qualification/test_lifecycle.py --example
python -I -B harnesses/windows/qualification/qualification.py <absolute-local-evidence> --plan-sha256 <sha> --lifecycle-policy lifecycle-policy.json --lifecycle-policy-sha256 <sha> --lifecycle-observations lifecycle-observations.json --lifecycle-observations-sha256 <sha> --json
```

Read [the contract](LIFECYCLE.md). Exit 0
matching scoped reported evidence, 1 incomplete/mismatch, 2 unsafe/malformed
or I/O. The example is inert data only; no native installer is run. Keep
native case execution and release decisions in the reviewed product workflow.

The [fixed synthetic recorder source](fixed-lifecycle/README.md) has a compiler-only source check:

`python -B harnesses/windows/qualification/fixed-lifecycle/test_fixed_lifecycle_source.py`

Never invoke the native recorder or fixture on the host; native execution
requires separately approved guest, account, package and policy evidence.

## Native startup and monitor-fit policy (synthetic only)

```powershell
python -B harnesses/windows/qualification/example_window_binding.py
python -B harnesses/windows/qualification/test_window_binding.py
```

Read [the policy contract](WINDOW-BINDING.md). No native window is observed,
resized or certified by these fixtures. Use the actual isolated native
controller and independently verified process/window identity for real tests.

## Fixed split-launch own-child control

See [the synthetic control](split-launch/README.md). From repository root run

```powershell
python -B harnesses/windows/qualification/split-launch/test_split_launch.py
```

This fixed, invisible two-dummy control is distinct from the native
installer fixture. Never substitute an application or arbitrary executable.
Non-Windows explicitly skips the compiled case; no real restart is proven.

## Fixed console-job membership diagnostic

Read [the diagnostic and limits](console-job-diagnostic/README.md).
Run only the reviewed disposable hosted workflow; do not run on an active
desktop, substitute arbitrary processes, or infer real capture readiness.

## Fixed dual-custody synthetic diagnostic (disabled)

Read [the fixed review and prior held evidence](dual-custody/README.md).
Keep SourceOnly enabled in this review copy. No automatic execution or
routine CI activation; do not substitute a product or arbitrary process.
An explicitly reviewed isolated hosted fixture requires separately pinned
source and workflow. Seven completed controls and one partial do not
qualify Windows 11 desktop, GUI backup covers, real capture or release.

## Synthetic same-volume replacement recovery

Run `python -B harnesses/windows/qualification/test_replacement_recovery.py`.
The suite creates its own fresh temporary directory; never substitute live
paths. See the [qualification guide](README.md#synthetic-same-volume-replacement-recovery).
The Windows call touches only synthetic fixture members; no application,
installer, global state, queue or user files are used.

## Stable adapter observation validation

Read [the synthetic contract](STABLE-ADAPTER-OBSERVATIONS.md). Run
`python -B harnesses/windows/qualification/test_stable_adapter_observations.py -v`
using invented identities only. No OS observation or VM admission follows.
