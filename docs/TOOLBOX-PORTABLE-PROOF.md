# Record what a portable app leaves behind

Use PortableProof from the Toolbox to record the files in one folder before
and after a sample run. PortableProof does not start the app and does not
change its files.

    $tool = 'E:\DevTools\Toolbox.ps1'
    & $tool portable-proof snapshot --root E:\Sample\AppPortable --report E:\Reports\before.json
    # Run the sample app separately, then close it.
    & $tool portable-proof snapshot --root E:\Sample\AppPortable --report E:\Reports\after.json
    & $tool portable-proof diff E:\Reports\before.json E:\Reports\after.json

Save each new report outside the sample folder. The Toolbox does not
overwrite a report. The diff lists the files added, changed, and removed.
Use `--registry-export` only for a selected registry export file if applicable.
PortableProof does not read the live registry. Exit 3 on diff means
differences were found. It does not mean the tool failed.

The snapshot reads at most 4,096 entries and 512 MiB of ordinary files.
The Toolbox refuses symbolic links, Windows junctions, hard links, and
special files in the selected folder. Use trusted sample folders which
other processes are not changing during the snapshot. The report cannot
show a change made outside the selected paths or a change reversed
between snapshots. It is not a complete test of portability.

## Scoped installer and portable lifecycle comparison

Use [the qualification lab's lifecycle mode](../harnesses/windows/qualification/LIFECYCLE.md)
to compare reviewed before/installed/upgraded/uninstalled/portable-old and
relocated observations, including exact package/payload identities, selected
retention and process-chain evidence. PortableProof remains the folder/export
snapshot and diff tool; the lifecycle intake reads saved normalized observations
only, and does not launch, relocate, install, or scan a live registry.
Neither establishes global zero residue or a release verdict.

## Synthetic proof

The [sample app](../fixtures/testing/toolbox-portable-proof/sample-app.py)
expects an owned folder named `sample-portable` with the file
`TOOLBOX-PORTABLEPROOF-FIXTURE` containing `synthetic`. In that folder,
put the script in `App` and put `settings.txt`, `old-cache.txt`, and
`keep.txt` in `Data`. Use disposable copies only. The script changes
settings, adds one file, and removes the synthetic cache file. Check that
`keep.txt` stays the same and that making the two snapshots does not
modify the sample.

The configured Toolbox uses a reviewed source revision of the
[PortableProof project](https://github.com/SeanShaffer88/PortableProof).
It checks the installed module files before it starts the program. This
does not turn an upstream source revision into an upstream release.

## Separate Linux build proof on Windows

The [DevTools WSL build sandbox](https://github.com/SeanShaffer88/DevTools/blob/main/docs/HELPERS.md)
is a separate tool. The [boundary fixture](../fixtures/windows/toolbox-sandbox-boundary)
requires an existing verified image. Copy the job and canary folders to
a new scratch location. Mount **only** the fixture's canary directory,
never the real Toolbox directory. Run the job with networking disabled
and use a new results folder.

Expected evidence: the Linux guest changes its own copy of the job input,
cannot change the mounted test file, has only a loopback network interface,
and does not run as root. Check the original host files against their
pre-run hashes. The disposable distribution must be absent after the run.
This is a Linux sandbox test on a Windows host. It does not test a Windows
installer or establish a separate virtual machine security boundary.
