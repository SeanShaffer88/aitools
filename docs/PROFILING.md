# Profiling and performance

## General command benchmarks

`tools/profiling/bench-cmd.(ps1|sh)` runs warmups and repeated commands, then
reports min/median/p95/max latency. `--fail-over-ms` enforces a p95 budget and
`--json` emits machine-readable output.

```bash
bash tools/profiling/bench-cmd.sh --runs 10 --warmup 2 --json -- python3 -c "print('ok')"
```

`tools/profiling/mem-profile.(ps1|sh)` records elapsed time and peak memory for
a child process. `tools/profiling/profile-godot.sh` handles Godot project runs.
Use the engine's built-in profiler for frame, rendering, and script-specific
analysis; deep integrations that require custom binaries are listed in
`docs/RESOURCES.md`.

Keep repeatable reports and thresholds in the target project's CI. Do not treat
a single noisy run as a reliable performance regression signal.

## File copy on Windows

Use the [Windows copy benchmark](WINDOWS-COPY-BENCH.md) to time stock
Robocopy and check the output of a trusted candidate executable on the
same synthetic file batch. The report keeps verification time separate.

To compare native buffered and unbuffered copies with matching verification,
use the [Windows sequential copy pilot](WINDOWS-SEQUENTIAL-COPY.md).

## Compare BLAKE3 hashing in memory

Use the [BLAKE3 memory harness](../harnesses/profiling/blake3-memory/README.md)
to compare single-thread and bounded two-thread hashing on the same synthetic
bytes. Use parity mode to verify the digest on boundary cases without timing.
This check does not estimate full copy performance.

## Synthetic descriptor I/O and SQLite catalog microbenchmarks

Use the [synthetic library benchmarks](../harnesses/profiling/synthetic-library/README.md)
to compare bounded positional reads and read-only mappings over an owned
generated fixture, and separate generic SQLite FTS/query/update costs.
Linux only: the tiny smoke checks invariants, not timings. Larger 50k
workloads and the contained child-signal diagnostic are explicit opt-in,
never CI; no application, provider, device or cold-cache claim.

## Optional synthetic tagged-audio metadata diagnostics

Use the [synthetic tagged-audio fixtures](../harnesses/profiling/synthetic-tagged-audio/README.md)
for fixed, temporary silence-only FLAC/MP3 parser adapter comparisons. Requires
trusted installed FFmpeg/ffprobe; not part of the regular no-media CI gate.
Tiny structural checks and opt-in larger tag boundaries verify fixture construction,
not actual parser, application, device or disk performance. No real audio inputs.

## Synthetic ZIP workloads and archive timings

Use the [bounded synthetic ZIP workload harness](../harnesses/profiling/archive-workload/README.md)
for deterministic file corpora, independent candidate ZIP/tree readback and
serial Python reference timings. Keep actual application timings, compression
quality, cache conditions, memory and cancellation evidence separate. The tiny
CI cases check correctness, not speed.
