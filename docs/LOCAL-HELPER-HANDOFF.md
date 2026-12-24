# Local Helper Handoff

For composing a new agent onboarding packet from already reviewed evidence,
use [Agent Handoff](AGENT-HANDOFF.md). This tool retains its original two
allowlisted local evidence adapters.

Use the existing [Tool Dispatcher](TOOL-DISPATCHER.md) to select a reviewed
recipe. Handoff can run one of its two offline evidence checks. Send the job
as JSON. The default is a plan; add `--run` to run the selected check.

Run these synthetic examples from the repository root:

    python tools/testing/local-helper-handoff.py fixtures/testing/local-helper-handoff/junit.json
    python tools/testing/local-helper-handoff.py fixtures/testing/local-helper-handoff/junit.json --run
    python tools/testing/local-helper-handoff.py fixtures/testing/local-helper-handoff/gate-failure.json --run

- `evidence / any / junit`: check an explicit JUnit report and required case list.
- `evidence / any / gate-failure`: find the first diagnostic for a failed
  GateRunner step. Supply the Git commit from separate trusted build evidence.

The reviewed catalog selects the recipe. The request supplies only exact
selectors and file inputs. The adapter chooses the executable and arguments.
There is no shell, queue, network mode, VM control, package publication,
model execution, or agent account access. Keep the Python interpreter and
toolbox checkout trusted. Inputs must be regular files under the request
folder; avoid folders another process can change during a run. This is not
an OS sandbox.

Python 3.11 or later. Exit 0 produces a plan, matching evidence, or a useful
failure brief. A brief does not pass the failed check. Exit 1 means the
check did not pass or timed out. Exit 2 means no approved route or invalid
input. Review diagnostics for private details before sharing. The tool does
not bind evidence to an artifact or replace native device or release tests.

Run the offline tests:

    python harnesses/testing/test_local_helper_handoff.py
