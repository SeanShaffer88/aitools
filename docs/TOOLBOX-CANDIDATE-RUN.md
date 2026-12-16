# Run one reviewed candidate and keep a receipt

The installed Windows Toolbox can prepare, run, and verify the
single-file Python check without edits to the project. Use a trusted
reviewed change. For the output check, both copies of the program run
in the Linux guest. The default checks syntax only.

```powershell
$tool = 'E:\DevTools\Toolbox.ps1'
$input = @('--root', $src, '--patch', $patchFile, '--file', 'sample.py',
           '--name', 'sample-test', '--expect-stdout', $expectedFile)
$plan = & $tool candidate-run @input | ConvertFrom-Json
# Review the change, the pinned input digests, and the selected check.
& $tool candidate-run @input --execute --approve-sha256 $plan.plan_sha256
```

Use the [candidate examples](TOOLBOX-CANDIDATE-CHECK.md) for sources,
patches, and the optional expected-output file. Each run needs a new
lowercase name in the configured scratch folder. The preview starts no
guest and writes no job files. It checks the approved image digest file,
available disk space, launcher pins, and exact source inputs.

The run uses a fresh copy. Windows keeps open read handles on the staged
files, launcher, image, and digest file while the sandbox runs. Use a
trusted scratch folder without outside writers. The sandbox verifies the
image bytes, runs without a Toolbox mount or networking, and removes its
guest. Use the pinned Toolbox launcher for execution. It does not accept
a custom sandbox command.

The check validates the run, step order, exit codes, result logs, original
inputs, and guest removal. A normal test failure can have a receipt. If
the run or the evidence does not match, the command reports unverified and
does not claim a pass. It keeps the test and logs separate from the
project.

The receipt binds the staged files, image, host report, and result logs by
SHA-256. It is local engineering evidence, not remote attestation, a
security certificate, or permission to publish. One output or syntax test
cannot replace your project's release checks.
