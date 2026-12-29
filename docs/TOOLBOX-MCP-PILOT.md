# Try local Toolbox discovery

The default pilot exposes two read-only lookups to a compatible local MCP client.
It is not started or connected by Toolbox. It has no listener, credentials, or project access.
In the default mode, the server uses only metadata in its source and does not run commands.

Configure a trusted local client's stdio launch with your Python executable and
arguments `-I -B /absolute/path/to/tools/testing/toolbox-mcp-discovery.py`.
There is no automatic profile change. Remove that entry to turn off access.

The pilot implements [2025-11-25 stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports),
[initialization](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle),
and [tool discovery and calls](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).
It accepts one JSON object per UTF-8 line, up to 4 KiB including the newline.
An oversized or unfinished line closes the connection. No resources, prompts,
HTTP transport, or other protocol versions are implemented.

Run `python -B harnesses/testing/test_toolbox_mcp_discovery.py` to verify a fresh
process with synthetic messages. This is wire-protocol evidence only. It does not establish compatibility with ChatGPT.

The [MCP Python SDK](https://pypi.org/project/mcp/1.26.0/) also passed a local
client check on Windows. It negotiated 2025-11-25 over stdio, listed both
read-only tools, and returned the expected ctxslice description. It did
not use ChatGPT, HTTP, or any project files.

For a repeatable optional SDK check, see [Local MCP Python SDK smoke check](../harnesses/testing/mcp-sdk-smoke/README.md).


## Test the fixed Windows Quick check

A local desktop client can opt in to one additional action:
`toolbox_quick_check`. It takes no arguments. Configure the stdio server
with `--enable-windows-quick-check PWSH PWSH_SHA256 TOOLBOX TOOLBOX_SHA256`.
Use absolute paths to the installed PowerShell executable and Toolbox launcher.
Review both files before recording their exact SHA-256 hashes. Do not use
a PowerShell alias. Put those four values only in the local launch settings.

For example, use these arguments after the Python executable:

    -I -B <discovery script> --enable-windows-quick-check <pwsh.exe> <SHA-256> <Toolbox.ps1> <SHA-256>

Use `mcp.json` in a local desktop plugin to provide the stdio command and
arguments. Keep the server local. See the [plugin package guide](https://developers.openai.com/plugins/build/plugins).
No network listener or account connection is needed for stdio.

The action checks the two file hashes when called. It runs only
`Toolbox.ps1 ready --text`, with no caller-supplied paths or flags. It returns
one status: ready, not-ready, or unavailable. It does not send paths or raw
logs to the client. The Toolbox can still write its normal local audit record.
This check does not run project tests, start WSL, or authorize another action.

Use a trusted user account and a reviewed installation. The pins detect
ordinary changes, not a different process with the same user's access that
can change the files during a check. If a pin becomes stale, review the new
file before replacing its pin. Do not add this route to a remote listener.
Web and mobile ChatGPT do not run this local stdio server.
