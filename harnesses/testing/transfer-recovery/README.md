# Transfer recovery fixture

Check a file copier when two conflicts are resolved in separate retries.
This Python 3.10+ harness uses only synthetic files and the standard library.
It does not install or start a file copier.

## Run the trial

1. In PowerShell, from this folder, run:

   ```powershell
   $fixture = python transfer_recovery_fixture.py init
   python transfer_recovery_fixture.py check $fixture initial
   ```

2. In the copier, copy the three files **inside** the fixture's `source`
   folder to `destination`. Do not copy the source folder itself. Enable
   destination verification and choose **do not overwrite**. Check that only
   the clean file arrived with `check $fixture first-copy`.
3. Move `b-conflict.txt` from `destination` to the fixture root. Retry the
   unresolved files. Run `check $fixture first-retry`. Close and reopen the
   copier. Keep any job receipt in the fixture root, not in `destination`.
4. Move `c-conflict.txt` from `destination` to the fixture root. Retry again.
   Run `check $fixture second-retry`. Check that the two moved files are still
   present. Remove the scratch fixture when finished.

Run each check with `python transfer_recovery_fixture.py` before the arguments
above. Use a fresh fixture for each app or run. Record the build, verification
options, what was attempted each time, and every action needed to continue.
Note whether the app distinguishes a file checked on the current attempt from
one checked on an earlier attempt.

## What the check proves

Exit 0 means the expected names and SHA-256 hashes match at that checkpoint.
Exit 1 means a mismatch or unreadable item. Exit 2 means setup or usage failed.
Matching hashes alone cannot show that identical bytes were never rewritten.
Use the app's attempt log or observe file writes if that distinction matters.
This does not test speed, power loss, NTFS metadata, or byte-offset resume.
It does not verify the copier's own status labels or count operator actions.

Run `python -m unittest -v` from this folder to test the harness itself.
