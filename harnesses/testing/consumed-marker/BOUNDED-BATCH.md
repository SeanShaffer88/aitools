# Exact file roster and bounded batch plan checks

Use this small standard-library Python 3.10+ helper to check a planned file-copy
delta and a synthetic batch schedule before preparing an actual copying test.

It shares the strict JSON and relative-path parser from consumed_marker.py.
It does not duplicate the consumed-marker transition check or the native
transfer-recovery fixtures. It reads no files, starts no process, opens no
network connection, and does not copy or remove anything.

## Run the invented examples

From this folder:

    python -B -m unittest -v test_bounded_batch.py

The test fixture uses only invented file names and short text values. It
computes example SHA-256 digests in memory. The helper can also be imported:

    from bounded_batch import batch_schedule

    print(batch_schedule([
        ("dir", 2),
        ("file", 7),
        ("file", 8),
    ], max_files=2))
    # [(3, 2, 17)]

The returned triples are total entries, files and supplied elapsed milliseconds.
These are model values, not measured times.

## Compare a planned delta

Import compare_plan and pass its six named byte/hash arguments. The existing
test_bounded_batch.py contains a complete reproducible example.

Use roster schema 1 as documented in README.md in this folder. It includes
explicit parent directories and a file map with exact byte counts and lowercase
SHA-256 digests. All three rosters must be complete. This comparison supports
a smaller subset: at most 10,000 files, 2,000 directories, 256 MiB per file,
the same directory membership throughout, no removals, and exact declared
replacement and addition rows.

The review contract contains:

- schema: integer 1.
- old_roster_sha256 and new_roster_sha256: independently reviewed exact input
  byte digests.
- replacements and additions: explicit path lists with no case aliases.
- optional_marker: null, or a record with path and prior_evidence_sha256.
  The marker must be at most 4,096 bytes, present in both reviewed rosters
  with identical bytes/hash, and not a replacement or addition.

Use the separately reviewed contract digest and independently established
donor roster digest. The donor must contain the full observed old file rows,
including byte counts and hashes, with the sole optional exception of the
independently admitted marker. A missing marker does not prove consumption.
The marker payload is counted separately even when present in the donor.
The prior-evidence digest binds a supplied reference, not an actual check of
that evidence. Do not derive trusted digests only from unexplained received
data. Review and verify the actual contract and observations separately.

The helper rejects unknown membership, unplanned changes, duplicate JSON keys,
case-conflicting names, file/directory collisions, unsafe relative paths,
missing parents and malformed rows. The shared parser accepts only a narrow
portable ASCII path syntax. It does not support every valid operating-system
path, and passing its lexical check is not proof of safe filesystem traversal.

A successful comparison returns counts only and explicitly marks
filesystem_verified, marker_consumption_verified and execution_verified false.
A Held exception means no usable result. Do not use the exception or a
successful result as authority to launch a copy, resume or release a product.

## Batch and interrupted-pass decisions

batch_schedule accepts a bounded list of (kind, elapsed milliseconds) tuples.
Kind is file or dir, and elapsed is a nonnegative integer supplied by a test.
The default boundaries are 512 entries, 512 files or 5,000 milliseconds,
whichever is reached first at a completed-entry boundary. One long entry may
exceed the time threshold. The function validates all input before returning
a complete schedule; it uses no real clock, worker or filesystem.

recovery_plan is a planning model only. A gate failure, missing independent
admission or missing prior control evidence returns hold. A verified complete
copy receipt, untouched target and new independent admission may allow a
fresh full readback after interrupted verification. An interrupted copy or
payload phase requires a fresh target by this model. The input booleans are
synthetic facts, not verified permissions.

## What this does not prove

It cannot establish file identity, reparse-point or hardlink safety, held
handles, source immutability, completeness of actual observations, offline
isolation, actual gate frequency, elapsed performance, crash durability or
successful recovery. The shared roster parser observes supplied data only.
Use actual bounded native checks and separate readback against a trusted
manifest where required. Do not skip a necessary test because this model
passed. Keep personal or private paths and raw logs out of public examples.
