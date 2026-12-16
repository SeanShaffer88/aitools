# Select checks for a saved Git change

Use `check-plan` to put the checks for changed files first. It reads two
saved Git revisions and a reviewed check list. It does not run tests.

    & 'E:\DevTools\Toolbox.ps1' check-plan --repo E:\Repo\Example --base COMMIT --head HEAD --recipe E:\Path\checks.json

Use your project's reviewed check list. See the
[Change-to-Check Planner](CHANGE-TO-CHECK.md) for its format. The
[starter check list](../fixtures/testing/toolbox-check-plan/starter.json)
is an example. It is not a substitute for the project's release rules.

The plan looks at both names when it sees a file rename. It reports files
that do not match any rule. A file with no rule still needs review. The
plan keeps every check marked as always required, including release checks
and manual checks. It does not waive another project requirement.

The base must be part of the selected newer revision's history. The
command does not read or change uncommitted edits. It uses local Git
only and does not contact GitHub. It gives each selected check a count
and the first twelve matching paths, to keep the output short.

- Exit 0: a plan is ready.
- Exit 1: some changed paths need review.
- Exit 2: the recipe or the Git revisions could not be used.

No exit result means that a test passed. Run the selected tests separately
and record their actual results.
