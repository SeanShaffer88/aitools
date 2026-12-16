# Toolbox run controls

Use version 0.2.0 of the Toolbox command line to check work before it can
affect a project. The commands below can also run directly from aitools
with Python 3.11 or later.

## Check a simple change

    python tools/testing/toolbox-isolated-run.py fixtures/testing/toolbox-run-controls/change.json --root fixtures/testing/toolbox-run-controls --workers 2 --dry-run

Remove `--dry-run` to check the proposed change in memory. The recipe names
exact permitted files, replacements, and checks. A replacement must have one
exact match. Independent jobs can run at the same time. If two jobs could
change or read the same file while one of them changes it, the tool refuses
the full job list. It also refuses links and ambiguous path names.

If a check fails, the tool discards all pending changes. The original files
stay unchanged, even when all checks pass. A passing result is a proposal
for review, not a change to the project. This is not a system sandbox or a
launcher for agents or arbitrary programs. Use an owned, stable workspace
without outside writers.

## Preview a full release

    python tools/testing/toolbox-release-plan.py fixtures/testing/toolbox-run-controls/release.json

The plan lists the build, tests, package checks, manual checks, signing, and
publication steps in dependency order. It reports a total estimate and the
longest chain of dependent steps. The estimates come from the recipe. Check
live memory and disk separately with `Toolbox.ps1 headroom build` (or
the `vm`, `android`, or `docker` profile). No step starts in this mode.

A deterministic step can show as a reuse candidate only when its earlier
receipt and the current input and output hashes agree. The receipt must
identify the graph, source, tool version, and tool hash. Required manual,
verification, signing, and publication steps remain on the plan. The
planner reads a receipt and does not create one or prove that a build ran.

## Reduce a supported failure

    python tools/testing/toolbox-repro.py --root fixtures/testing/toolbox-run-controls --file bad.py.fixture

Use a real relative `.py` path when you run the command. For this example,
copy `bad.py.fixture` to a temporary `bad.py` first. The tool removes lines
while checking that the same Python parser error still occurs. It prints the
smaller case. It does not execute Python source or reproduce runtime or build
errors in this version. A result can contain selected source. Keep it private
unless you first check it for restricted information.

## Audit and local drafts

On the configured Windows PC, the front door records approved Toolbox
commands in a private local folder. It checks the pinned program files
before it starts them. Get the version with `Toolbox.ps1 --version`, or
check the registered program files with `Toolbox.ps1 verify-pins`.
A changed program does not run until a maintainer reviews and updates its pin.

Invocation records contain the tool name, a hash of arguments, result, and
time. They do not copy command text or environment variables. Audit records
cover the Toolbox commands and selected child tools that use this front
door, not every program on the PC or every child started by a build script.
The pins check installed files before use. They do not prove that a process
cannot change a file after that check. Do not use paths an untrusted process
can modify.

The local draft command needs a private policy with schema 1, an absolute
`root`, and a list of exact relative paths in `read`. Use forward slashes
in the list. The tool reads only an allowed target and up to four allowed
reference files. It keeps known credential variables out of the local
draft environment and refuses common credential text. It cannot detect
every secret. Do not select files or type a task that contains credentials.

For one audited local model attempt, the full request goes to the private
audit folder before the local model receives it. The tool does not send
that record to ChatGPT or GitHub. A draft goes to the existing review
folder, not into the project. Do not put audit records or program pins in
a shared project repository.

The controlled change, release plan, and parser-case tools have wall time
limits. Their own file, input-size, and worker limits also apply. This does
not impose a system-wide memory limit on compilers, Docker, or other apps.
