# Change-to-Check Planner

Suggest checks for the files that changed. Start with the cheap checks. Keep
manual and release requirements explicit.

Run these commands from the repository root in Git Bash on Windows, or in a
shell that preserves binary output on Linux:

    git diff --name-status -z -M BASE HEAD -- > ../changes.nul
    python tools/testing/change-to-check.py fixtures/testing/change-to-check.json ../changes.nul

Replace BASE and HEAD with the reviewed revisions. This compares committed
trees only. It does not include staged, unstaged, or untracked work. The
fixture is an example recipe, not a substitute for your project rules. Keep
the diff outside the checkout if possible.

Use a version 1 recipe with a list of checks. Each check has a unique id, a
label, a kind (automatic, manual, or release), a rank from 0 to 100, an always
boolean, and a list of path patterns. Lower rank means earlier. Path patterns
are case-sensitive shell-style patterns; a star also matches a slash.
Set always to true for all requirements that must stay visible regardless of
the diff, including mandatory manual checks. The example maps installer files
to lifecycle checks, Godot input to replay, and Markdown to documentation
checks. It retains the release review for a docs-only or empty diff.

The planner considers both sides of a rename or copy and retains deleted paths.
An unmatched path returns exit 1 and needs review. Exit 2 means invalid input,
such as a malformed recipe, unsupported status, or non-UTF-8 path. Exit 0 means
all supplied paths matched (or none changed), not that any test passed. The tool
does not run Git, invoke tests, read the checkout, or verify the completeness of
a recipe. No commands can be placed in recipes. Always review the plan before
using it with GateRunner. Do not treat the plan as approval to release.

Use the [Tool Dispatcher](TOOL-DISPATCHER.md) after you confirm the job scope.
