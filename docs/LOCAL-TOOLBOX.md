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

Run the synthetic offline tests:

    python -B harnesses/testing/test_local_toolbox.py
