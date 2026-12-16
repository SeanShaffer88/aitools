# Prepare a Python syntax check in a separate copy

This command prepares a job for the DevTools Linux build sandbox. It
accepts an exact text change to one existing Python file. It makes a copy
with the proposed change. It does not edit the project.

Run this example from the aitools checkout in PowerShell. Use a new job
folder and a new result folder outside the project.

```powershell
$src = (Resolve-Path 'fixtures/testing/toolbox-candidate-check').Path
$job = Join-Path (Resolve-Path 'E:\DevWork').Path 'candidate-example-job'
$result = Join-Path (Split-Path $job) 'candidate-example-result'
$inputs = @('--root', $src, '--patch', (Join-Path $src 'good.diff'),
            '--file', 'example.py', '--job-folder', $job)
$plan = python -B tools/testing/toolbox-candidate-check.py @inputs | ConvertFrom-Json
# Review the change and these inputs before supplying the approval hash.
python -B tools/testing/toolbox-candidate-check.py @inputs --approve-sha256 $plan.approval_sha256
```

The plan records SHA-256 hashes of the source, patch, job definition, and
candidate copy. The command refuses a different input after approval.
It refuses edits that need a line offset, repeated matches within 20 lines,
edits to multiple files, and existing job folders. Use private, trusted folders that other processes
do not change during the check. Check the hashes of the staged files
against the report before starting the sandbox.

Use the [DevTools build sandbox](https://github.com/SeanShaffer88/DevTools/blob/main/docs/HELPERS.md)
with a trusted WSL image and its SHA-256 file. Keep networking off.
Set the paths to the script and the reviewed image. The sandbox cleans
up its temporary Linux instance.

```powershell
& $sandboxScript -JobFolder $job -Destination $result -ImagePath $verifiedImage -NoDevTools -WorkspaceSizeMB 256 -ResultsSizeMB 16 -Json
```

Check the reported step exit code. The good patch must pass.
Make a separate job with the supplied bad.diff sample. That job must fail
with a Python syntax error. Check that example.py did not change.

The plan and staging steps do not start WSL or run Python from the project.
The sandbox compiles the staged file but does not execute it. This checks
Python syntax only. It does not check imports, verify behavior, run a Windows
build, or replace any required project or release test.
