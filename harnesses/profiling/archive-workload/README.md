# Synthetic ZIP workload and reference timings

Create the same bounded, original file corpus for archive-engine comparisons,
check a candidate ZIP or extracted tree independently, and run an optional
serial Python standard-library reference. No application is launched,
no user data or external assets are read, no files are overwritten or
deleted, and no compression engine is installed.

## Usage

Python 3.12+; from the repository root. Use a new absolute local scratch
directory under your own authority. Paths here are examples, not defaults.

```powershell
python -I -B harnesses/profiling/archive-workload/archive_workload.py create --root E:\qa\zip-fixture --profile tiny
python -I -B harnesses/profiling/archive-workload/archive_workload.py reference --root E:\qa\zip-reference --profile tiny --trials 3
```

Linux: replace the path with a new directory under a trusted local scratch
parent, for example `/tmp/zip-fixture`. No existing root is accepted for
create/reference. Preserve all generated artifacts; remove only separately
reviewed scratch directories when finished.

The `tiny` corpus has 21 files, 74,752 bytes. It includes many small files,
one larger compressible file, deterministic high-entropy and mixed content,
a Unicode name, zero-byte file and empty directory. `standard` explicitly
opts into 133 files (about 8 MiB total) and the same categories at larger sizes.
The manifest is reconstructed from fixed original generators, not trusted
as arbitrary names or hashes. All source file bytes are reproducible. The
reference uses fixed ZIP metadata, deflate level 6, separate trial folders
and at most five trials. It does not simulate precompressed media formats.

## Compare a separately reviewed application

1. Create one fresh same-profile fixture per independent trial in an isolated
   workspace. Use the same target version, settings, input shape and intended
   archive options; preflight approved project scopes and disk/memory.
2. Use your project's reviewed command or existing harness with the source
   directory. Keep output and logs outside the source. For program timing,
   use the existing [command benchmark and memory profiler](../../../docs/PROFILING.md)
   only with a reviewed per-run fresh destination or a single trial. Do not
   repeatedly run a command into the same output folder. Record candidate
   revision/identity, invocation, actual exit, skipped files, CPU and peak
   memory if observed. Do not discard failed/canceled trials.
3. Preserve the exact produced archive and, by a reviewed ordinary file copy
   in this scratch fixture, place a copy named `result.zip` at the fixture
   root. If testing extraction, choose a fresh separate output named
   `extracted`. Check each independently. The checker never extracts a
   candidate output.

```powershell
python -I -B harnesses/profiling/archive-workload/archive_workload.py check-zip --root E:\qa\zip-fixture --profile tiny
python -I -B harnesses/profiling/archive-workload/archive_workload.py check-tree --root E:\qa\zip-fixture --profile tiny
```

By default names are exact, relative to the source contents. A folder-drop
engine may include a fixed top-level `source/` prefix. Select
`--name-layout source-folder` explicitly for that contract (both checks);
the verifier never strips unknown prefixes. By default the empty directory
must be present; parent directory ZIP entries may be implicit.
`--directory-policy files-only` permits omission of the one empty directory
and reports whether it was present. This is a narrower compatibility result,
not equality to the strict directory-preserving contract. Never silently
ignore missing files, duplicate/case-conflicting names or skipped input.
The source tree and manifest must also still match.

## Measurements and verification limits

Reference timings include writing/closing a generated ZIP, safe reference
extraction into a newly created tree, and separately timed independent
verification. Reports include every trial's wall/CPU milliseconds, min,
median, p95 and max wall times, archive bytes, method counts and hashes.
Not a benchmark of a consuming application or a parallel engine. No peak
memory claim; use the existing reviewed profiler separately if needed.
Warm/cold cache is uncontrolled, and the tool never flushes caches.
For production decisions, compare multiple controlled runs with matched
compression quality/size, preserved payload and names, separately recorded
memory, actual cold/warm conditions and cancellation/partial-output behavior.
Do not interpret a single elapsed time as a speedup.

Before reading candidate ZIP members the verifier checks a bounded ordinary
archive (max 12 MiB), fixed local header/EOCD and central-directory count
(max 160), exact known member names, collision checks, exact declared sizes,
ordinary file/directory attributes, supported Store/Deflate and no encryption.
No ZIP64, split, self-extracting or comment-bearing archives are supported by
this fixture. Bounded decoded member lengths, CRC reads and independently
generated SHA-256s must agree. No unknown member name is used as an output
path; reference extraction writes only exact known names in a new fixture.
Tree verification reads fixed expected directories/regular files, refusing
symlinks, reparse points, hardlinks and extra/missing entries using the
reviewed archive-integrity helpers. This is a small owned/quiescent fixture,
not a hostile-writer sandbox or robust parser for arbitrary malicious ZIPs.
It does not establish historic file identity, ACL/timestamps, trailing hidden
data outside a decoder's declared length, full ZIP-format fidelity or
application-native behavior; metadata beyond the tested fields is unmeasured.
Safety/cancellation and invalid member tests still use the existing
[archive integrity fixture](../../../docs/ARCHIVE-INTEGRITY-FIXTURE.md)
and project-specific controls. A successful independent readback is not
proof that the target actually ran, that it wrote nowhere else, or that
a release is qualified.

Exit 0 is the selected successful operation; 1 is an observed fixture mismatch;
2 is invalid usage, unsafe/failed creation or I/O/format error. Structured
output does not expose arbitrary supplied member names or filesystem paths.
An error can leave an incomplete scratch root; do not reuse it. Use only
explicit bounded synthetic inputs, not personal or project data.

Run the tiny regression suite (no production benchmark):

```bash
python3 -I -B harnesses/profiling/archive-workload/test_archive_workload.py
```

CI runs only the tiny tests; the optional standard profile and real
application comparisons are not CI, nor release requirements.
