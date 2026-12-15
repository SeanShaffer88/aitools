# Compare BLAKE3 hashing in memory

Compare single-thread streaming BLAKE3 with BLAKE3's own Rayon API. This
standalone Rust harness creates 64 MiB of synthetic bytes in memory. It takes
no file or directory path and does not map files, run a copy, or read app data.

## Run

From this directory, with a Rust toolchain:

    cargo run --locked --release -- --parity-only
    cargo run --locked --release

Cargo may fetch the pinned dependencies on its first build. Add `--offline`
after the dependencies are cached if you need a network-free build. The harness
itself makes no network requests.

Parity compares one-shot BLAKE3, 1 MiB streaming updates, and parallel 1 MiB
and 4 MiB updates. The parallel paths use one dedicated pool of two threads.
The 13 lengths include empty input, 1024-byte BLAKE3 chunk boundaries, 1 MiB
and 4 MiB input-buffer boundaries, and inputs close to or equal to 64 MiB.
One changed-byte case must produce a different digest. A mismatch fails the
run. Use `--parity-only` to skip timing.

The timing run warms each path, then takes nine samples per path in rotating
order over identical 64 MiB input. Mode 0 is single-thread streaming at 1 MiB;
mode 1 uses two threads and 1 MiB updates; mode 2 uses two threads and 4 MiB
updates. Times are in milliseconds per hash, not end-to-end transfer times.
An example local Windows 11 x64 run gave medians of 11.087, 5.795, and
5.511 ms. These numbers are specific to one synthetic run on one host.

## Limits

This tests digest parity and elapsed time for owned, in-memory synthetic
bytes. It does not measure disk I/O, network I/O, cold-cache behavior,
allocation time, concurrent file jobs, overall CPU cost, or throughput in a
file copier. It does not test file races, pause or cancellation, top-level
verification, or release safety. Do not use it to choose production defaults
without a matched end-to-end workload.
