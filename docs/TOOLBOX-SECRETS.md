# Keep credentials out of Toolbox jobs

The Toolbox launcher starts pinned tools with a short list of ordinary
Windows and build settings. It does not copy other environment variables,
including GitHub and cloud tokens, into the child process. Standard
settings can still contain local paths. The launcher records a hash of
the arguments, not their text or the environment. Do not put a secret
in a command argument, a project input, or a local AI prompt.

For a future reviewed consumer that actually needs a credential, the
toolbox_secret_env.py library supports a named environment variable or
a Windows Credential Manager generic entry. The workflow id and exact
executable hash must be part of the approved binding. Vault entries must
start with Toolbox/ followed by that workflow id and a slash. The lookup
does not enumerate the vault. An unapproved or missing entry stops the
lookup. Only the reviewed consumer can receive the selected credential;
the helper does not print it or change the parent environment.

The default Toolbox tools and unattended local queue have no secret
bindings. This version does not set up production credentials or give an
AI model or custom recipe access to the vault. A host program can still
read other data it has permission to read. Use the isolated build
environment when you need file and network limits, not only a clean
environment.

The native test creates and removes a unique synthetic session entry.
It does not use an existing credential.
