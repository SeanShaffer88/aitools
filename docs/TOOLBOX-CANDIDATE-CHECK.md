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

## Check what the program prints

Add --expect-stdout with the absolute path of a JSON file that contains
one string. For example, "42\n" means the two digits followed by a line
break. Use the [behavior sample](../fixtures/testing/toolbox-candidate-behavior)
to try it:

- Use sample.py as the source, fix.diff as the patch, and expected.json
  as the expected output. The original prints 41. The copy prints 42.
- Run a new job with wrong.diff. The code is valid Python, but it prints
  43. The syntax step passes and the output check fails.

Preview the plan and approve it as shown above. In the installed Toolbox,
use candidate-check in place of the direct Python command. The plan names
the recipe and records hashes for the two scripts, the expected output,
the comparison script, and the job definition. Before you run the job,
check that the staged files still match those hashes.

This is an option for trusted, reviewed, self-contained scripts only.
The sandbox runs both the original and the proposed copy without input,
arguments, or project packages. It requires both scripts to return zero,
with no error output. The original must print something different from
the expected output. The proposed copy must print the exact expected
bytes. If the original is already correct, the proof fails. Each script
has five seconds and a 4 KiB output limit for comparison. The receipt
shows the match result and the byte count. It does not print the output.

Run only in the disposable Linux sandbox, with no DevTools mount and no
network. The staging command never runs either script. This is proof of
one output for one selected input condition, not a general project test
or proof that code is safe to run.
