# Fixed split-launch synthetic control

Distinguish launch issued, process returned, exact process bound, owner bound,
and receipt prepared/confirmed. If any step fails, latch the failure and do
not launch a second instance. This is a fixed demonstration, **not** a generic
application launcher or a native application-restart qualification.

From the repository root, on Windows 11 x64 with Python 3.10+ and the
in-box .NET Framework x64 C# compiler:

```powershell
python -B harnesses/windows/qualification/split-launch/test_split_launch.py
```

No input path, arbitrary process, executable argument, installation, network
or elevation. It creates a new temporary directory, builds two benign
children and the test drivers from source, computes SHA-256 of the exact built
children, and compiles the native driver with those pins. It checks the pins
before either launch. No prebuilt binaries are needed. A non-Windows run
checks source scope and explicitly skips the compiled native case.

- 52 pure assertions: one-shot launch, wrong PID/session/start/image/hash,
  absent or mismatched owner, stale identity and missing/failed receipt.
- 19 native assertions: the original returned process handle stays live
  across exact path, hash, session and creation checks; the fixed child
  creates an invisible message-only window and reports its own HWND over
  its redirected stdout; the parent verifies PID, expected class and
  invisibility and rechecks before confirming a create-new flushed exact
  receipt. A second fixed child exits immediately and cannot bind or cause
  a relaunch. A receipt collision preserves the sentinel's exact bytes.

Example of a successful *synthetic* result (counts only):

```text
Pure split launch/owner/receipt checks: 52 passed.
Native checks: 19 passed.
```

The children exit naturally within a few seconds, no host visible UI, no
window activation or input injection, no arbitrary PID search, no access
to other processes or application profiles. The temporary receipt stores
only the fixed stage, launch count and built image digest, not PID/HWND,
session, timestamp, absolute paths or user data. A prepared receipt alone
does not mean confirmation; the final live identity recheck must pass.

Hashing the file at the observed image path verifies those on-disk bytes,
not the loaded executable memory, publisher authenticity or protection
from a hostile concurrent same-user modification. This assumes an isolated
trusted scratch directory; no generic authentication guarantee is made.
The child itself creates the message-only window; the parent's check proves
ownership/class/invisibility, not an independently queried window type or
real application behavior. Timing is bounded and not a performance
benchmark. No installer, restart persistence, foreground, physical input,
DPI or release claim follows from these cases.

The existing [lifecycle recorder](../fixed-lifecycle/README.md) has its own
query-limited PID/token identity binding and must not be executed on a host.
This demonstration instead observes only the original handle returned by
its own fixed child launch; it never reopens a PID or acquires privileges.
For a real application, use the [qualification runbook](../README.md),
[window-binding policy](../WINDOW-BINDING.md) and independently reviewed
bounded native controller and evidence. Do not substitute this synthetic
test for the product's mandatory native gates.