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

## Move safety fixture

`move_recovery_fixture.py` creates and checks synthetic files only. It
does not run a copier, remove a source, or inject a fault.

```powershell
$fixture = python move_recovery_fixture.py init
python move_recovery_fixture.py check $fixture initial
```

Use `source/move-sample.bin` with the `first` and `second` targets.
The second target initially holds different data of the same size.
Use a no-overwrite mode. After a first-target success and second-target
refusal, check `partial`. The source and conflict must both stay intact.
After a supported retry and reported Move success, check `complete`.
Both targets must match and the source must be absent.

Use fresh seeds for fault cases:

- `init --seed ready`: both targets and source match. If source removal
  fails, check `ready`; the source must remain and Move must not report success.
- `init --seed changed-source` and `init --seed changed-destination`:
  test a stale removal request when one file was replaced with different bytes
  of the same size. Check the corresponding phase; the source must remain.

The fixtures describe the expected states. A separate test must inject
faults and check the app's reported status. Snapshots cannot prove the
order of writes, crash durability, or filesystem metadata. Run
`python -m unittest -v` to check the fixture itself.


For a separate check of named streams, UTC write time and file identity on
actual second-volume NTFS fixtures, use the
[NTFS cross-volume fixture](../../../docs/NTFS-CROSS-VOLUME-FIXTURE.md).

## Synthetic Move receipt replay

Use Python 3.10 or later. Run from this folder:

~~~powershell
python move_receipt_replay.py move-receipt-example.jsonl
python -m unittest -v
~~~

The sample uses fictitious object identities and a placeholder digest. The
validator reads one bounded JSON Lines file only. It checks sequence and
job identity, verifies that all planned targets have matching records,
requires a recheck immediately before intent, and separates acceptance of
an API call from observed source absence. Each line must end in a newline.
The sequence is the only clock. Rechecks use the plan's target order.

Exit 0 means the synthetic record sequence is complete. Exit 1 means a
well-formed prefix still needs evidence. Exit 2 means the input is invalid.
No result authorizes removal, retry, or cleanup. This tool does not read
or hash any source or destination, establish actual file identity, detect
every kind of record corruption, prove durability, or test an operating
system's behavior. The separate Move fixture can check expected file
contents, but neither tool replaces fault injection on a real candidate.

## Native NTFS rename probe

Run on Windows x64 with PowerShell 7:

~~~powershell
./ntfs-rename-probe.ps1
~~~

It creates one new folder under the local temporary directory. Optionally
pass an existing ordinary NTFS directory with `-ScratchParent`. The probe
uses known synthetic bytes only. It asks Windows to rename a held file
without replacing an existing target. It checks that a collision preserves
both files and, after parking that synthetic target, that the successful
rename preserves file identity, payload SHA-256, last-write time and a
synthetic origin marker. The JSON reports the scratch directory so you can
inspect or remove it. The script does not remove existing files.

This checks the stated move on one Windows host. It does not certify a
copier, recovery after a restart, remote volumes, replacement, or ACLs.
It does not permit a product to skip its own path-race or interruption tests.
