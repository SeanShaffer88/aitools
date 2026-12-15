# Test Bench Preflight

Check available host RAM and free disk space, then check recent observations for
one named test bench. Run this before a long test, not as an app release gate.

    python tools/testing/test-bench-preflight.py --kind virtualbox --target synthetic-vm --facts fixtures/testing/bench-running-not-responsive.json --min-ram-mib 4096 --min-disk-mib 2048

The checked-in fixture is deliberately stale. The test harness supplies fresh
synthetic observations for both success and failure cases. Exit 0 means all
checks passed, 1 means not ready, and 2 means invalid command arguments.

Use Windows 11 x64 or Linux on the host. Set the RAM threshold for the workload
and the disk path to the volume the test will use. Linux reports host available
memory, not a container's memory limit. RAM and disk checks take a snapshot,
not a guarantee about future capacity.

## Supply facts from your test bench

Keep real facts in a trusted local JSON file. Use these fields:

- `schema_version`: integer 1.
- `target`: exact stable VM UUID or emulator serial, equal to the command argument.
- `kind`: `virtualbox` or `android-emulator`.
- `observed_at`: UTC ISO 8601 time ending in Z. Record it after you verify all facts.
- `reservation`: use `clear` only after checking your existing project reservation
  or confirming the current authorized job owns it. Otherwise use `busy` or `unknown`.
- `state`: `running` for the VM or `attached` for the emulator. Use `unknown` if unavailable.
- `method`: `desktop-input` for a harmless input action with a confirmed visible
  response in an authorized, idle disposable Windows guest. Do not use a running
  status, an old screenshot, or a cursor movement alone as desktop proof.
  For an already attached emulator use `read-only-android-probe` only after a
  bounded read-only request to the exact device returned. Otherwise use `unknown`.
- `responded`: JSON boolean. Use true only for that observed response.

The tool never calls VirtualBox or ADB, starts a server, sends input, acquires a
lock, or starts or stops a device. It cannot authenticate observations. If the
project has no suitable probe, leave the method and response unknown and inspect
the bench manually. Do not copy synthetic facts into a live recipe. A response
only verifies the stated observation, not app behavior or ongoing availability.

## Use with GateRunner

Add an optional first step to a reviewed local recipe. Use the script and its
arguments as separate items. Pass 0 onward; stop early on 1 and inspect the
check reasons. Keep the facts file private and recheck the resource and reservation
immediately before any action. Do not make this advisory tool a release gate.

Example first step (adapt paths and thresholds to your local recipe):

    [gate]
    name = "local-test-bench"

    [[step]]
    name = "preflight"
    command = ["python", "tools/testing/test-bench-preflight.py", "--kind", "virtualbox", "--target", "approved-clone-id", "--facts", "local/bench-facts.json", "--min-ram-mib", "4096", "--min-disk-mib", "2048"]

Run this recipe from the repository root. Add your existing test step after
preflight. The command needs no shell expression.
