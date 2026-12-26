# Synthetic library performance microbenchmarks

A small, standalone Linux host benchmark for distinguishing positional file IO from SQLite
catalog query/write costs. No music/audio, personal files, app source, passwords, telemetry,
network, database path or user-supplied content. Default workloads are intentionally tiny
(256 generated records); optional up to 50,000. These are not app, Android, mobile storage,
energy, thermal or end-to-end scan benchmarks.

## Requirements and usage
Linux POSIX C++20 compiler and Python 3 standard library with SQLite FTS4 enabled.
No pip dependencies, database service, downloads or special permissions.

From this directory, build into an owned temporary directory:

    build_dir="$(mktemp -d)"
    g++ -O2 -std=c++20 -Wall -Wextra -Wpedantic -Werror synthetic_descriptor_bench.cpp -o "$build_dir/descriptor-bench"
    "$build_dir/descriptor-bench"
    python3 -I -B synthetic_catalog_bench.py
    python3 -I -B test_synthetic_benchmarks.py

Optional larger workload:

    "$build_dir/descriptor-bench" --records 50000 --trials 3
    python3 -I -B synthetic_catalog_bench.py --records 50000 --trials 5

Descriptor accepts 1..50,000 records, trials 1..5; SQLite 1..50,000 rows, trials 1..9.
Numeric options only; schema and generated records are fixed. Exit 0 means
checks passed, 1 is runtime/check failure, 2 is invalid usage. Optimized
Python (-O) is refused because it disables required invariant checks.

## Exactly what it measures
Descriptor: creates a unique private mode-0700 temporary directory and a
mode-0600 file of records × 512 synthetic bytes (up to 25.6 MB), fsyncs,
reopens read-only using an independently checked file identity and no-follow,
unlinks the verified file, removes the owned directory, and closes the
original writer. No arbitrary input path. There is no external writer in
this owned fixture workload; this is not a security boundary against hostile
same-user concurrent path changes. Cleanup is scoped to its own temporary
identities; a failure can leave a synthetic fixture rather than delete an
unverified replacement. Three fixed small spans per record (256 selected
bytes/record, max 12.8 MB/trial). Checks all mode checksums against the
checksum of the generated spans before reading; the tiny smoke independently
computes the same expected value. Compares pread with one FD, whole-fixture mapping
(best case owned immutable container), duplicate+fstat+pread per record, duplicate+fstat+
page-aligned map/unmap per record. Repeats/rotates order, reports median/min/max, elapsed CPU
user/system, minor/major fault deltas and process RSS high-water. Warm OS cache only; cache is
not cleared. RSS is process-lifetime peak, not live allocation or per-mode isolated peak.
No actual per-file provider, disk-open, parser, decoder, JNI or application data cost.

SQLite: creates its own unique temporary directory and generated generic external-content FTS4
catalog with WAL and explicit triggers/foreign keys. Measures initial row+relation insert,
full snapshot, exact rare/broad/miss FTS term and LIKE queries, folder page and a synthetic
experimental composite index (checks results unchanged), no-op revision/snapshot transaction,
1% update with stable IDs/FTS consistency, one delete/reinsert and FK/integrity assertions.
Only this synthetic temporary database is touched; closed then temporary directory cleaned.
No app-specific wording or schema. No claim SQLite FTS token search is interchangeable with
substring search. SQL timing includes Python result materialization and host SQLite, not
a mobile ORM or actual UI. Process peak RSS is Python+SQLite aggregate high-water.
Large workload may briefly use tens of MB DB/WAL and ~100 MB process RSS depending on host.

## Optional truncation-safety demonstration
Explicit opt-in only, never part of CI or affected by ambient environment
variables. Run `"$build_dir/descriptor-bench" --truncate-probe`.
It forks a child using a separate unique tiny synthetic file; sets and
checks zero core limits and a non-dumpable child (no parent/global setting
changes), unlinks its checked fixture and removes the private
directory, maps read-only, truncates its own separate writable descriptor, verifies
positional read returns EOF, then deliberately accesses an invalidated mapped byte. On Linux
expect SIGBUS in only the child, checked by parent. No user files, no signal
recovery, no deliberate crash in ordinary default tests. The child verifies
its non-dumpable state and zero core limits; system signal logging can still
occur. If unable to fork/disable dumping or the expected child signal is not
observed, the probe exits with failure, never a pass. Do not use this
pattern in production. A successful stat before mapping does not protect against concurrent
external truncation; bounded pread can surface short/error reads safely instead.

## Verification and limits
Two Linux smoke tests exercise default and minimum sizes, independent
checksum parity, catalog invariants and cleanup, invalid options, and refusal
of optimized Python. Timing is never asserted. A missing required host
compiler or SQLite FTS4 is a failure; no Windows support is claimed. The Linux
CI runner executes only these tiny tests; its existing explicit --skip-cpp
option omits the descriptor test while retaining the catalog test. The 50k
workload and deliberate child signal probe are manual opt-in diagnostics,
not CI or release gates. Hardware/OS scheduling/storage/cache state can vary. Use repeated
controlled application/device measurements and isolate traversal/parser/DB/UI costs before
choosing a production optimization. No test creates or reads a music library or large media corpus.

After the optional runs above, remove only that generated binary and its empty
directory:

    rm -- "$build_dir/descriptor-bench"
    rmdir -- "$build_dir"
