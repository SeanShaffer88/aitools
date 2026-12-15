# Windows sequential copy pilot

Use synthetic files to compare Python buffered streams, Windows CopyFileExW,
and CopyFileExW with COPY_FILE_NO_BUFFERING. Run on Windows with Python 3.11
or later. This tool never opens a real source file and never replaces a file.

```powershell
py -3 harnesses/profiling/windows_sequential_copy.py --safety-only
py -3 harnesses/profiling/windows_sequential_copy.py --size-mib 8
py -3 harnesses/profiling/windows_sequential_copy.py --size-mib 32 --destination-root "D:\Scratch"
```

The destination root is optional and must already exist. The tool only writes
inside new temporary folders. Use an empty scratch parent on a local volume
with at least 256 MiB free. It deletes its temporary data after the run.

All three paths write to a fresh staging file, flush the output, and reread
both the source and the output for the same SHA-256 check. The report separates
copy and flush time from verification time. It measures all six orders of the
three paths. The source is synthetic and storage cache state is uncontrolled.
Unbuffered copying is not zero-copy. Verification can still use the cache.

The safety probe checks refusal to overwrite a synthetic sentinel and requests
native cancellation after the first partial transfer. It requires the Windows
aborted result, no remaining staged file, and an unchanged source. It does
not prove pause, restart, runtime cancellation limits, filesystem metadata
fidelity, hostile path protection, or power-loss durability. Do not compare
the timings to another application with a different verification pipeline.
See the [Microsoft CopyFileExW reference](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-copyfileexw).
