# Windows copy benchmark

Compare the same synthetic file batch in fresh destinations. Use this harness
to check content and measure elapsed time. The harness uses stock Robocopy
and can also run a trusted candidate executable.

```powershell
py -3 harnesses/profiling/windows_copy_bench.py --profile small
py -3 harnesses/profiling/windows_copy_bench.py --candidate "C:\Tools\candidate.exe" --profile mixed --runs 4
```

Use Python 3.11 or later on Windows. The script writes only in temporary
directories. It requires 256 MiB of free space and uses no real input files.
The fixture uses a fixed seed. Each run uses a new empty destination.
The script checks exact output names and SHA-256 digests and fails on any
difference, process error, or 60-second command timeout.

## Candidate interface

The optional executable must accept `candidate.exe QUEUE.json --workers N`
and return 0 for complete success. The JSON contains `files` (absolute source
file paths) and `destinations` (one absolute empty directory for this test).
Use this adapter for a candidate that verifies its own copies. For other
interfaces or verification policies, use stock Robocopy mode or adapt the script.

## Read the report

- `copy_process_seconds` includes process startup. candidate includes its own
  verification; Robocopy does not. Do not use this field for a raw speed claim.
- `independent_verify_seconds` measures the same output checks for both tools.
  The harness does not read or hash the source again for each timed check.
- The first run starts with Robocopy. The order reverses on alternate runs.
  The fixture is newly written and caches are not cleared. Treat every row as
  cache-uncontrolled. Worker counts are requested limits, not equal scheduling.
- This test uses plain files and one temporary volume. It does not test sparse
  files, metadata parity, concurrent modification, recovery, network shares,
  cold-cache throughput, or TeraCopy itself.

See [Robocopy options and exit codes](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/robocopy).
