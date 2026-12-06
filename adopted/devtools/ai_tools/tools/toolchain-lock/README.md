# ToolchainLock

Capture or compare the resolved PATH order and selected executable identities without invoking the executables. Records SHA-256, selected PATH entry, and PE machine/architecture when the file is a PE image.

```powershell
py -3 -m ai_tools toolchain-lock --capture .\toolchain-lock.json --tool python=python --tool git=git --json
py -3 -m ai_tools toolchain-lock --compare .\toolchain-lock.json --json
```

`--capture` creates a new lock only; existing paths are refused. Repeat `--tool NAME=COMMAND` to select an explicit tool set. Without `--tool`, a conservative common set is resolved. JSON is the default; `--json` is an explicit dispatcher alias and `--text` prints a short summary.

Exit codes: `0` pass/captured or unchanged; `1` invalid input, IO failure, or lock refusal; `2` PATH/tool identity drift. The lock records local paths and can reveal machine configuration; review it before sharing. Hashes identify executable bytes, not SDK completeness, licensing, or successful builds. Tools are never executed.
