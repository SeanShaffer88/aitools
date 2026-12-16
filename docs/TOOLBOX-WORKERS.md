# Run separate Toolbox workers

Use the version 0.4.0 command line to run small checks in separate local
processes. These workers do not have an AI model, a shell, or a command to
run project code. A successful edit job returns proposed text only.

## Preview and run a job list

The example below uses temporary input data from aitools. In a configured
PowerShell session:

    $tool = 'E:\DevTools\Toolbox.ps1'
    $root = 'E:\Repo\aitools\fixtures\testing\toolbox-workers'
    $plan = & $tool workers "$root\jobs.json" --root $root --workers 2 | ConvertFrom-Json
    $plan | Format-List
    & $tool workers "$root\jobs.json" --root $root --workers 2 --execute --approve-sha256 $plan.plan_sha256

Use an exact file list. A job can use only its named file from that list.
The worker receives those file bytes and its options, not the project path.
Up to four workers can run at a time. If jobs claim access that can conflict,
the Toolbox refuses the job list before it starts a worker. An approval hash
also becomes invalid if the inputs or the job list change.

Use a literal text check, an exact one-place replacement, or a Python
syntax check. These are the only job types in this version. Each worker
has an eight-second limit. The runner bounds file sizes and starts workers
in empty temporary folders. This is not an operating system sandbox for
arbitrary programs, and the Python syntax check never executes the file.

The original files do not change. If a check fails or a source file changes
during work, the Toolbox discards all proposals from that run. A passed
proposal still needs review and the project's regular tests.

## Reuse a check or read a receipt

Use an existing private folder outside the project with `--cache-dir`.
Use the same option for the preview and the run. The Toolbox can skip a
literal or syntax check if the approved options, input bytes, worker, and
Python program match a verified pass. It never skips a proposal, a failed
check, or a check from another workspace. It does not delete old files.

Use `--receipt-dir` with an existing private folder outside the project
to save small check receipts and outputs. It exports receipts for flat file
names that the validator can check, not for proposals. A preview makes no
receipts. Use `worker-receipt --help` to see the check and statistics
commands. Statistics count recorded results and elapsed time. They do not
measure model output, token charges, or the quality of an applied fix.
Use only receipts from a folder you trust. A hash can detect a changed
file, but cannot show who made a receipt.

## Review a text patch

    & $tool patch-check "$root\example.patch" --root $root --allow message.txt --max-offset 1

This reports the lines where a patch would go. The default offset is zero.
With a larger offset the old lines must match exactly at one place. The
checker refuses a repeated match, an overlap, or a missing file. It also
refuses binary patches, file creation or removal, and rename patches.
It supports standard final-line markers from the local draft tool.
It does not edit any files or run tests. Use it before you apply a proposal
in a separate Git task area.

## Direct use and tests

Run the corresponding scripts in `tools/testing` with Python 3.11 or later.
Run `test_toolbox_workers.py`, `test_toolbox_worker_builtin.py`,
`test_toolbox_patch_check.py`, and `test_toolbox_worker_receipt.py` in
`harnesses/testing`. The configured command line keeps the normal Toolbox
audit log. Direct use does not add a Toolbox audit record.
