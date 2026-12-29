# Local MCP Python SDK smoke check

The raw JSON-RPC tests check the servers' wire contracts. This optional smoke
check uses an actual third-party client library, the
[MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), to check
a second layer: whether that client can initialize the server, discover the
expected tools, read fixed synthetic results and observe a deliberate refusal.

## Run

Use an already available Python environment with Python 3.12+ and the MCP
SDK. The check does not install packages, download a model, connect to a
remote service, change client configuration or execute arbitrary commands.

From a reviewed checkout:

```sh
python -I -B harnesses/testing/mcp-sdk-smoke/smoke.py
python -I -B harnesses/testing/mcp-sdk-smoke/test_smoke.py -v
```

The default profile launches only the repository's read-only Toolbox discovery
server. It verifies the exact two tool names, a testing-category query, the
public ctxslice description and an invalid synthetic ID refusal. The Windows
Quick check option is not enabled. Toolbox uses an admitted temporary
parent (Windows LOCALAPPDATA/Temp or POSIX TMPDIR, falling back to /tmp);
it does not accept a path argument. POSIX checks ordinary path identity,
not the underlying filesystem mount type.

The optional FileTypeTestPack profile launches that specific repository
server. It only requests a PNG description and a no-write plan for one
synthetic PNG, verifies matching text and structured JSON, and expects an
invalid ID refusal. It never calls generate, verify, or a semantic oracle.
Select an **existing dedicated local scratch parent** outside your
home directory and every repository, with no links or aliases. The harness
reuses the fixed FileType core's local scratch admission before creating
anything, including the Windows fixed-drive and ordinary ancestor
checks. It creates a new temporary container for capture and a separate
server scratch child. Cleanup verifies each directory identity and removes
only the same empty directory, never recursively. Unexpected contents or an
ambiguous identity are retained and cause failure. If this happens, inspect
the new aitools-mcp-sdk-* directory in the admitted parent; the JSON receipt
deliberately omits its path. The server independently
validates its own scratch directory. This is not a hostile concurrent
filesystem race guarantee.

```powershell
python -I -B harnesses/testing/mcp-sdk-smoke/smoke.py --profile filetype --scratch-parent E:\DevWork\McpSyntheticScratch
```

The example path must exist first. Use `--profile all` with the explicit parent
to run both profiles. A platform or temporary folder rejected by the server is
not permission to weaken its scratch restrictions. Choose an eligible scratch
parent or record that the FileTypeTestPack check was not run.

## Read the result

The JSON reports client SDK version, negotiated protocol, the server script's
SHA-256, discovered tool names and completed fixed checks. The result does not
include raw responses, scratch paths or captured server error output.

- Exit 0: All selected profile checks passed.
- Exit 1: A selected profile failed.
- Exit 2: The SDK, Python isolation flags or required scratch admission were
  unavailable. This is not a pass. Argument errors also exit 2.

Each request gets a five-second read timeout and each profile receives a
30-second asynchronous deadline. These are cooperative limits, not proof
of arbitrary process-tree containment or safety against hostile servers.
Only the two reviewed local repository scripts can be selected. No custom
command, external endpoint, service account or project file input is accepted.

## Verification and limits

The Windows 11 x64 check passed with MCP Python SDK 1.26.0: five fixed
Toolbox checks and five fixed FileTypeTestPack checks. Both negotiated
protocol 2025-11-25, reported empty server stderr and scratch, and left the
reviewed server script hashes unchanged. All 13 pure validation and admission
tests and the seven existing raw Toolbox MCP tests also passed.

On Linux, MCP Python SDK 1.29.0 passed all five default Toolbox checks,
negotiating protocol 2025-11-25 with empty server stderr and scratch and an
unchanged server script hash. All 13 pure tests and seven raw Toolbox tests
passed there as well. The Linux FileTypeTestPack SDK profile was not run:
the available scratch path was refused because it was inside a repository.

These results do not prove general MCP conformance, 2026-07-28 negotiation,
all tools, remote HTTP, any other client/SDK version or ChatGPT integration.
The fixed FileTypeTestPack profile did not call generate, verify or semantic
oracles. This is not a release gate or a security sandbox. For another
product, retain this pattern but write independent expected tool names,
synthetic workflow and refusal checks for that product. Do not copy raw
application reports to public repositories.
