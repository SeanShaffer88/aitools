# Tool Dispatcher

Use this offline tool to select one reviewed validation recipe. Give it an
explicit job kind, platform, and scope. It does not accept task descriptions
or executable commands. Run this example from the repository root:

    python tools/testing/tool-dispatcher.py --catalog fixtures/testing/tool-dispatcher.json --job-kind installer --platform windows-11-x64 --scope lifecycle --bench windows-11-x64

The synthetic catalog also has `godot / android / touch` and
`docs / any / docs-only` examples. `any` is a literal, not a wildcard.
Omit `--bench` when availability is unknown. Use `--bench none` when no bench
is available. Other values are `windows-11-x64`, `android-device`,
`android-emulator`, and `offline`.

The tool returns one JSON object:

| Status | Exit | Meaning |
| --- | --- | --- |
| recommended | 0 | One recipe matches. Read its reason and prerequisites. |
| unknown | 1 | No recipe matches the job, platform, and scope. |
| bench-unavailable | 1 | A recipe matches the job, but not the reported bench. |
| ambiguous | 1 | More than one recipe still matches. Review the catalog. |
| invalid-input | 2 | Correct the selectors or catalog. |

The version 1 catalog contains a bounded list of recipes. Each has a unique
`id`, an exact `job_kind`, `platform`, and `scope`, and nonempty lists of
`benches` and `prerequisites`. Use the example for supported values. The
tool rejects unknown fields and prerequisite IDs. Review any new recipe
before use. A marked-compatible bench is a user report, not a probe.
An emulator recommendation does not clear a physical-device check.

Use the [Change-to-Check Planner](CHANGE-TO-CHECK.md) to identify which
areas changed. Confirm the scope, then use the recommendation to find
the reviewed procedure. The Dispatcher does not inspect your changes,
start another tool or agent, verify evidence, change required checks,
or approve publication. There is no network or VM access in the tool.

Run the offline CLI checks:

    python harnesses/testing/test_tool_dispatcher.py

For one reviewed offline evidence check, use [Local Helper Handoff](LOCAL-HELPER-HANDOFF.md). It runs only its fixed adapters and never executes arbitrary recipes.
