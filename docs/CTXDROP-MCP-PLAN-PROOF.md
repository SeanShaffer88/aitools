# CtxDrop preview and MCP smoke proof

Use this on Windows 11 x64 with Python 3.11 or later. Take both SHA-256 values
from a trusted staging receipt. The harness hashes the bundle and its embedded
server before launching that server in a new temporary portable workspace.

```powershell
python tools/windows/verify-ctxdrop-mcp-plan.py --help
# Replace the examples with the matching artifact and exact receipt values.
python tools/windows/verify-ctxdrop-mcp-plan.py --bundle .\candidate.mcpb --bundle-sha256 $bundleHash --exe-sha256 $serverHash --scratch .
```

The test makes only synthetic files: `sample.txt` contains "synthetic source"
and an existing `sample.html` contains "previous result". The CLI preview may
name a new output folder, but must not create it. The MCP plan must skip the
HTML input, predict `sample_2.html`, and leave fixture files untouched. The
server's existing start/stop-only log is allowed. The real MCP call must create
the predicted file and leave both original files intact.

Use only trusted, hash-pinned CtxDrop bundles. This test runs the supplied
program; it is not a sandbox for arbitrary software. It covers one built-in
conversion through actual stdio and CLI entry points. It does not prove every
action, installer behavior, accessibility, or authenticity of an untrusted
hash receipt. It uses no installed CtxDrop state, no private sample files, and
no network calls in the harness.
