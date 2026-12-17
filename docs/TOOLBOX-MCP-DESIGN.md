# Design: read-only Toolbox discovery through MCP

This is the design for the [opt-in stdio pilot](TOOLBOX-MCP-PILOT.md). It does not change access to the Toolbox.
Use the [ChatGPT quick start](CHATGPT-QUICKSTART.md) and
[local Toolbox CLI](LOCAL-TOOLBOX.md) today.

## Scope

An owner can opt in to a local connection from a compatible client. The
connection can help the client select a tool, but cannot run it. The first
version should expose only these two named operations:

| Name | Input | Result |
| --- | --- | --- |
| toolbox_list | One fixed task category, or no category | Up to 12 reviewed tool IDs and their purposes |
| toolbox_describe | One exact, reviewed tool ID | Purpose, required programs, supported platforms, limitations, and a repository-relative guide path |

Start with reviewed entries for ready, check-plan, ctxslice, and
release-plan. Describing a tool does not invoke it. Do not export its flags
as callable actions. Do not expose tools automatically from the manifest.

## Trust and limits

- Use fixed operation schemas and a separate, reviewed map of tool
  descriptions included with the implementation. Do not load user
  configuration, logs, repository content, or a live manifest at request
  time. A manifest update alone cannot change what the client can access.
- Check inputs on the server. Reject unknown names, fields, IDs and
  categories. Limit IDs to 64 ASCII characters, requests to 4 KiB, and
  responses to 8 KiB. Return a short error when a requirement is not met.
  Do not fall back to another command or return a partial description.
- Return only static metadata. Never expose credentials, environment
  variables, local paths, source files, or diagnostic logs. Do not accept
  paths, URLs, command text, or arguments for other tools.
- Use a local client-to-process connection. Do not listen on a network port,
  start other processes, run project code, write files, or reach an external
  service. Stop if the reviewed metadata fails its integrity check. Use an
  unprivileged account and do not inherit access to project credentials.
- The client must treat every response as data, not as authority. A
  description, Markdown link, or suggested next step cannot grant
  permission to call another tool, share data, or make changes.

## Execution stays separate

The Toolbox CLI remains the execution interface. It has its own tool pins,
local settings, previews, and approval checks. After discovery, select the
actual checkout and tool version, then read the guide. Preview the command
when supported and obtain any approval that the execution workflow
requires. A successful lookup is not a passed test or permission to run a
command. There is no mutation mode, including a dry-running mutation mode,
on this interface.

## Acceptance before opt-in

1. Confirm that both listed operations work with each supported local
   client version. Unsupported versions must fail safely. Do not claim
   compatibility with ChatGPT unless it is tested through that entry point.
2. Confirm that supported IDs and categories return only the approved fields.
   Confirm that the guide paths exist in the reviewed revision.
3. Reject unknown operations, oversized messages, extra fields, path
   traversal strings, and forged metadata. Check that including unsafe
   entries in the main manifest adds no callable operation.
4. Verify that a lookup leaves files and process state unchanged and initiates
   no network activity. Include an unavailable CLI and absent credentials in
   the test environment. No tool described by the lookup should start.
5. Test that removing the opt-in connection stops access without changing
   the CLI or its approvals.

Record the exact client, platform, source revision, and tested limits.
Do not enable a connection until the selected client and its access are reviewed.
\nThe separate [Windows Quick check pilot](TOOLBOX-MCP-PILOT.md#test-the-fixed-windows-quick-check)\nis an explicit local-client option. It does not change this discovery-only default.\n