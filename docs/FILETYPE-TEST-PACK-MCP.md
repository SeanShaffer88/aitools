# FileTypeTestPack local stdio MCP

A thin local adapter to the existing bounded synthetic fixture core. There
is no service, network listener, package installation, tool auto-registration,
arbitrary file access or sample execution. The server never starts external
semantic parsers; verification is exact bytes against the declared recipe
and manifest. A verified fixture is not proof that a target application
supports the file type. Run the separately reviewed independent CLI oracle
when that is a required check.

## Configure an explicit local scratch root

Use a trusted local MCP client's stdio command configuration, with installed
Python 3.12+ and the reviewed source checkout. Choose a new dedicated local
scratch folder outside the source checkout and user home; create it yourself
first and use its literal absolute path. Example config shape (replace the
illustrative paths with your own authorized local paths):

    {
      "command": "<absolute-reviewed-python>",
      "args": [
        "-I", "-B", "<absolute-reviewed-source>/tools/testing/filetype-test-pack-mcp.py",
        "--scratch-root", "<absolute-existing-dedicated-scratch>"
      ]
    }

Use the exact reviewed Python executable with both -I and -B; these flags
isolate imports and prevent creating bytecode caches beside the source. Direct launch without
both flags is refused.
The server does not create the scratch root or select a folder automatically.
Remove the client entry and close its stdio process to stop access. Do not
install a global hook or expose the server through a network proxy. Keep
all generated test packs separate from real user files and repositories.
No special privileges.

## Tool contract

| Tool | Arguments | Result |
| --- | --- | --- |
| filetype_list | optional profile, default all | Fixed reviewed catalog |
| filetype_describe | exact id | One recipe and expected properties |
| filetype_plan | name, optional profile (default core), optional nonempty unique select array | Read-only plan, exact manifest and plan_sha256 |
| filetype_generate | same name/profile/select and approve_plan returned by this process's plan | New bounded pack, manifest_sha256 and opaque pack_id |
| filetype_verify | pack_id and exact manifest_sha256 returned by generate | byte-verified or refusal/mismatch; semantic_oracles: not-run |

Available profile and ID enums come from the reviewed core catalog. The current combined catalog exposes `core` (12), `negative` (6), `structured` (14 including four negatives), and `all` (32). Legacy explicit original IDs preserve their original manifest bytes. Names
are literal short child names, never paths; a name cannot contain separators,
traversal, device names or arbitrary extensions. An empty explicit selection
is refused. The generated manifest is the same canonical form as the CLI.
The plan hash binds the selected recipes, exact manifest bytes, scratch
identity and name. Review the exact plan before calling generate. A plan
does not create a directory and the approval is consumed before attempting
creation; no implicit retry or overwrite. The server remembers at most
16 pending plans and admits at most 16 generation attempts per process
(including failed attempts). Stop and review any retained partial pack.

Verify accepts only a pack_id minted by successful generation in this
live process and the matching manifest SHA. No path, file name, command,
executable, oracle selector, credential or input archive is accepted.
There is deliberately no restart re-admission, import, delete or cleanup
tool. A client can inspect a retained pack using the separately authorized
CLI, which has its own exact validation requirements. This MCP adapter is
not a general file browser or shell.

## Safety and limitations

Operator-selected scratch admission uses the core local fixed-drive,
ordinary-path, ancestor and directory identity checks. The adapter retains
ancestor holds through the process lifetime, rechecks scratch identity on
each tool call, uses the exact core plan/generate logic (with a private
original reservation-identity callback, not exposed on the wire or CLI), and retains pack
ancestor/group/ordinary-file holds and root identity through byte
verification. An actual Windows regression demonstrated the OS could
rename a directory even while the existing ancestor handles were held:
generation targeting a replacement at the original name refused the
old approved plan before any write. Handles alone are not proof that all
rename paths are impossible. Identity rechecks and no-replace creation
remain essential. Path-based directory creation can still race hostile
same-user namespace changes between identity checks. The cooperative
scope requires dedicated scratch and no other concurrent manipulation.
Compromised local executables or OS behavior are outside the guarantee.
POSIX implementation uses core no-follow/identity checks; Windows
11 x64 is the qualified native route.

The adapter serves sequential, bounded JSON-RPC requests. One UTF-8 JSON
object per newline, at most 16 KiB including newline; invalid JSON/duplicate
keys/nonfinite numbers refused; oversize or incomplete line closes the
connection. Reply cap 192 KiB. Unknown/malformed arguments and unknown
tools refused, no path or command error leakage. Notifications never
generate files. It does not implement background tasks, concurrent in-flight
calls, streaming subscriptions, resources, prompts, mid-call cancellation,
HTTP or other optional extensions. No idle or absolute filesystem I/O
watchdog is provided; the client must bound its own subprocess wait. A
trusted finite local client is required, not an untrusted denial-of-service
boundary. Closing stdin exits the process; if the client terminates it
while writing, a partial pack may remain and is not eligible for
verification/reuse. No claim of a malicious-process sandbox.

Supported wire subset:

- [MCP 2025-11-25 legacy lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
  and [legacy tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools):
  initialize, notifications/initialized, ping, tools/list, tools/call.
- [MCP 2026-07-28 current versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning),
  [stdio](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)
  and [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools):
  server/discover, per-request protocolVersion/clientCapabilities metadata,
  complete result envelope, non-cacheable private discovery/list and calls.
  No reliance on legacy initialization for modern requests. Local opaque
  action handles are explicit tool arguments; they do not grant global
  filesystem permissions.

Actual 10-case headless stdio wire regression on Windows with the combined
original and structured synthetic fixtures: legacy and modern discovery/calls, CLI/MCP identical plan and
manifest, no writes before approval; unknown/path/oracle/invalid/stale/
unissued/replayed plans, caps, hardlink, tamper, replacement during enrollment
and after enrollment, and restart
refusal; oversized/unfinished frame, malformed/duplicate JSON, and actual
root-rename/replacement refusal. It does not test a particular ChatGPT
host or the modern full SDK beyond this wire subset. The existing locally
qualified MCP Python SDK 1.26.0 also passed legacy initialization, all five
tool discovery, structured (14) and all (32) plan/generate/verify with exact
CLI plan and manifest parity, and unowned refusal. The generated packs
then passed separate CLI independent semantic validation (32/32 fixtures,
39/39 individual oracle statuses across the all profile). No SDK
installation is necessary to run the adapter. The SDK test used legacy
protocol 2025-11-25; modern behavior is covered by actual manual stdio
wire tests, not a full modern SDK or ChatGPT host integration.

Run:

    python -I -B harnesses/testing/test_filetype_test_pack_mcp.py -v

Set FILETYPE_TEST_SCRATCH for local Windows; the harness creates and
cleans its own temporary synthetic subdirectories. CI runner temp is
allowed only if the core local scratch admission accepts it. No test
executes generated files or calls independent oracles.
