# Try local Toolbox discovery

This opt-in pilot exposes two read-only lookups to a compatible local MCP client.
It is not started or connected by Toolbox. It has no listener, credentials, or project access.
The server uses only metadata in its source. It does not run any Toolbox command.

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
