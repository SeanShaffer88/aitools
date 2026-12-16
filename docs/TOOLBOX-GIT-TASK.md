# Prepare a Git task

Use the Toolbox Git task command to make a separate work area from one local
Git commit. It leaves the current work area, including unsaved Git changes,
in place. Later, it can prepare local pull request notes from the commits in
the task branch. It does not send files, create a pull request, or run tests.

Use an existing task folder outside all Git work areas. These PowerShell
examples use a configured Windows Toolbox:

    $tool = 'E:\DevTools\Toolbox.ps1'
    $repo = 'C:\Projects\Example'
    $work = 'C:\TaskWork'
    $p = & $tool git-task prepare --repo $repo --work-root $work --task update-readme | ConvertFrom-Json
    $p | Format-List

Check the selected commit, new branch, and work area in the result. Then use
the plan hash to create the work area:

    $task = & $tool git-task prepare --repo $repo --work-root $work --task update-readme --create --approve-sha256 $p.plan_sha256 | ConvertFrom-Json

If the base moved or the chosen name is in use, the command refuses the
request. Make a new plan. Do not force a checkout or remove another branch.

After you make and commit the task changes, prepare the review notes:

    & $tool git-task draft --repo $task.work_area --base $task.base_commit --title 'Update the README'

The result contains a title, a list of committed file changes, and draft
notes. It does not contain uncommitted changes or test results. Record
the checks that ran before you send a pull request. The Toolbox does not
add, commit, push, or open a pull request through these commands.

## Limits

Use this tool only with a local project you trust. Work area creation refuses
configured Git filters, symbolic links in the committed tree, submodules, and
names that can refer to the same file on Windows. It uses no Git hooks and
does not fetch missing files. It supports at most 20,000 files and 256 MiB of
source data in the starting commit. These are limits for this command, not
resource limits for other programs. Two agents can use separate task areas.
That does not detect every overlap between later edits in both branches.

A failed creation can require local Git inspection. The tool does not
automatically remove a branch or a folder after an error. Use the normal
Git workflow to inspect and clean up a task after its review.

## Run directly and test

From aitools, use `python -B tools/testing/toolbox-git-task.py --help`.
The Windows Toolbox checks the Git program before it runs it and records
these calls in its private audit folder. Direct use does not use that log.

Run `python -B harnesses/testing/test_toolbox_git_task.py` to test these
commands with temporary local repositories.
