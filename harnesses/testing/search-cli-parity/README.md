# Search CLI parity and timing fixture (optional Linux)

Compare two **reviewed, explicitly selected native executables** that implement ripgrep-style arguments and JSON output. The harness creates 1,034 synthetic files (about 17 MB), then compares exact normalized match records, matched-file/count/context output, exit codes, expected positive results, and three repeated search timings. Nothing is downloaded or installed. No normal search command, PATH, real repository or user data is changed. This is useful when deciding whether a new search CLI belongs in an agent toolbox.

Requires Linux x86-64 with standard `/usr`, `/bin`, `/lib`, `/lib64`, Python 3.12+, bubblewrap (`bwrap`), working unprivileged user/PID/IPC/UTS namespaces, and `libseccomp.so.2`. Verify the executables from their official distribution separately. Pass each executable's independently established SHA-256; the script refuses mismatches, checks again at closure, and refuses to overwrite a report. Do not run with Python optimization switches or with elevated privileges. Run in an isolated disposable environment, not against unreviewed hostile software. The additional process namespace exposes system libraries and the two read-only executable paths plus synthetic data, denies socket creation and connection, and clears the environment; it is a narrow test boundary, **not a general malware sandbox**. If it cannot establish the basic filesystem/socket probe, it stops without running either executable. Do not override a failure or remove the boundary.

```sh
python3 harnesses/testing/search-cli-parity/check.py \
  --baseline /absolute/path/to/reviewed-rg \
  --baseline-sha256 BASELINE_BINARY_SHA256 \
  --candidate /absolute/path/to/reviewed-candidate \
  --candidate-sha256 CANDIDATE_BINARY_SHA256 \
  --report /path/to/new-result.json
```

Use the report to distinguish exact comparison outcomes from timing observations. The fixed corpus includes ignored/hidden files, binary data, UTF-8, CRLF, names with spaces, compressed input, sparse and common matches. The default seven alternating warm runs include startup/isolation overhead and verify the actual result each time. A successful exit means all 14 selected compatibility cases passed and the three benchmark outputs matched. An incompatibility blocks speed comparisons; errors and failed isolation are not a pass. No test asserts a speed improvement. Results depend on CPU, storage/cache, scheduler and tool versions. The harness does not establish full command compatibility, output ordering, every possible JSON event, cold-cache performance, Windows behavior, memory-safety or security. Do not replace an existing default based only on this result.

A reproducible experiment with ripgrep 15.2.0 and bgrep 0.1.9 on Linux found 14 matching cases; the program version and actual binary hash are included in the generated report, which stays local. It does not qualify the Windows build or establish a security guarantee.
