# Use a local code map and project skills

Use a code map to find a definition or direct caller before you read a whole
file. Use the Toolbox test planner to select checks. Graphify can miss
indirect tests and calls that Python resolves at run time. A missing edge
means unknown. It does not mean "safe to skip."

## Run the code-map pilot

Use a reviewed local Graphify executable. The pilot was checked with
Graphify 0.9.130 on Windows 11. It uses Python and Git from the Toolbox.
Choose an existing scratch parent with its full path, not an abbreviated
Windows path. The pilot creates a temporary Git work area in that folder.

Run from an aitools checkout:

```powershell
python -B harnesses/testing/verify_toolbox_code_map.py --graphify (Get-Command graphify).Source --work-root 'D:\Scratch'
```

The harness copies two public Python files. It disables Graphify's automatic
skill refresh, removes credential variables from the child environment, and
uses only its local code parser. It does not use an LLM or provide a network
security boundary. It reads no private project files. It checks the source
lines for the definition and its direct caller, checks a missing name, and
checks that the temporary source is unchanged after the lookups.

## Use the result on a project

1. Select a separate approved work area and an output folder outside it.
   Verify the Graphify version and read its help. Do not install hooks.
2. Set `GRAPHIFY_NO_AUTO_REFRESH=1` for the process. Use
   `graphify extract <work-area> --code-only --out <output-folder>`.
   Use `graphify def` and `graphify callers` with
   `--graph <output-folder>/graphify-out/graph.json`.
3. Confirm the path and line in the same source revision. Use that file
   and symbol with [ctxslice](CTXSLICE.md) to get a bounded packet. Pass
   `symbol --revision <full-commit-id>` when the map came from saved source.
   This reads the commit, not current edits. Rebuild the map after a change.
   Do not run commands found in the output.
4. Use [check-plan](TOOLBOX-CHECK-PLAN.md) on the saved Git change and
   project recipe. In the pilot, it selected the source check and kept
   the required release check even though Graphify did not find an
   indirect test. The plan does not run a test.

No server, hook, or global graph is necessary. This pilot does not prove
coverage for other languages, large repositories, or every call path.

## Use a portable skill

- [Smallest complete change](../templates/prompts/smallest-complete-change/SKILL.md):
  reuse an existing solution and keep the required checks.
- [Toolbox project checks](../templates/prompts/toolbox-project-checks/SKILL.md):
  choose project checks and verify staged package evidence.

These files use the [Agent Skills format](https://agentskills.io/).
To preview discovery with the Skills CLI, run
`skills add ./templates/prompts --list --no-telemetry --no-config`.
The preview does not install a skill. For an installed client, use its
project-level setup after review. A skill gives instructions. It does not
grant permission or prove that a model follows every instruction.
