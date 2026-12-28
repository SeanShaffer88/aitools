# Scoped instructions

Read the [root instructions](../../AGENTS.md) as well. Examples below are from the repository root.

## SoftGate (explicit local policy)

| Check | Actual invocation (from repository root) |
| --- | --- |
| Surface snapshot diff | python -I -B tools/testing/softgate.py check-surface --root fixtures/testing/softgate --policy surface-policy.json --json |
| Hygiene and test-file mappings | python -I -B tools/testing/softgate.py check-hygiene --root fixtures/testing/softgate --policy hygiene-policy.json --json |
| Layout, manifest and hashes | python -I -B tools/testing/softgate.py check-artifacts --root fixtures/testing/softgate --policy artifact-policy.json --json |
| Selected reported layout geometry | python -I -B tools/testing/softgate.py check-layout --root fixtures/testing/softgate --policy layout-policy.json --json |

Read [the policies and limits](../../docs/SOFTGATE.md) first. Exit 0 pass,
1 policy failure, 2 input/parse/I/O error. Only add --update-snapshot
to an explicitly reviewed surface update. No native project tests are waived.

## OpsForge (explicit local inputs)

| Check | Actual invocation (from repository root) |
| --- | --- |
| Change impact | python -I -B tools/testing/opsforge.py impact --root fixtures/testing/opsforge --diff changes.diff --policy impact-policy.json --json |
| Audit a diff | python -I -B tools/testing/opsforge.py diff-audit --root fixtures/testing/opsforge --diff changes.diff --policy audit-policy.json --json |
| Minimize synthetic repro | python -I -B tools/testing/opsforge.py minimize --root fixtures/testing/opsforge --fixture trace.json --json |
| Query ledger | python -I -B tools/testing/opsforge.py ledger query --root fixtures/testing/opsforge --ledger ledger.json --json |

See [the input contracts and append instructions](../../docs/OPSFORGE.md).
Supply a pre-generated textual Git diff; do not pass commands. Exit 0 pass,
1 finding, 2 input/parse/I/O error. Append only to an explicit approved
local ledger, not the checked-in example. No project gates are waived.

## Agent Handoff (reviewed local packet)

```powershell
python -I -B tools/testing/agent-handoff.py --root <checkout> --evidence-root <separate-private-folder> --request request.json --json
python -I -B harnesses/testing/test_agent_handoff.py --example
```

Read [the request contract](../../docs/AGENT-HANDOFF.md). Exit 0 means a matching
selected packet, 1 incomplete/stale evidence, 2 malformed/unsafe/input error.
Saved gate outcomes remain reported, not independently executed. Never share
a packet without reviewing its text for private data. No project gate is waived.

## Bounded saved gate view (read-only)

For SoftGate, GameGate and OpsForge JSON, save full stdout, stderr, actual
exit and source SHA locally. Use [Failure Brief](../../docs/FAILURE-BRIEF.md)
with the exact JSON hash and original exit to get at most 20 finding
pointers. View success is not gate success; inspect the full local report
as needed, preserve omitted counts and never waive required tests.

## Software Factory (operator handoff)

See [TOOLBOX-FACTORY](../../docs/TOOLBOX-FACTORY.md) for the reviewed local
Workstream/queue handoff. The coordinator never executes a queue. Its pure
synthetic regression suite is `python -I -B harnesses/testing/test_toolbox_factory.py -v`.


## Synthetic archive integrity fixture

Read [the fixed matrix and limits](../../docs/ARCHIVE-INTEGRITY-FIXTURE.md).
Use `python -I -B tools/testing/archive-integrity-fixture.py create --profile zip --root <new-absolute-scratch> --json`
to create tiny fixed fixtures. Run the separately reviewed target with each
case, save actual normalized statuses, then use
`python -I -B tools/testing/archive-integrity-fixture.py check --profile zip --root <same-scratch> --json`.
This tool does not run a target, accept arbitrary archives or waive any native
test. Check is read-only; create never reuses an existing root.

## FileTypeTestPack (synthetic fixture corpus)

Read [the core CLI, limits, and independent oracle guide](../../docs/FILETYPE-TEST-PACK.md). Select a new child of a dedicated local scratch root; plan before generation, then verify the exact manifest SHA. Never execute samples. The test harness uses `FILETYPE_TEST_SCRATCH` for a dedicated local scratch root or CI `RUNNER_TEMP`.

For optional local stdio MCP use [the adapter contract](../../docs/FILETYPE-TEST-PACK-MCP.md); it never runs independent semantic oracles.
