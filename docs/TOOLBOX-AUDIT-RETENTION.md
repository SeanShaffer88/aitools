# Review Toolbox audit retention

Inventory the private audit folder:

    python -B tools/testing/toolbox-audit-retention.py --audit-root <private-audit-folder>

The output gives counts, file bytes observed, and the oldest completed run
age in whole days. It does not list file names, paths, or run IDs. It reads
only the two outer run records. It uses file metadata for prompt and child
records and does not read their contents.

To include opaque candidate run IDs in a **local** cleanup plan:

    python -B tools/testing/toolbox-audit-retention.py --audit-root <private-audit-folder> --days 30 --keep-newest 100 --plan

Both limits must permit a candidate. The tool keeps the newest 100
completed runs by default and protects runs whose newest observed
record, directory write, or finish time is less than 30 days old.
It excludes incomplete runs, runs with unpaired child files, malformed
or future outer records, and runs with unknown entries or links.
An incomplete run can be active or abandoned; this tool does not decide.
Unexpected files at the audit root are counted, not opened or traversed.

The report is a snapshot, not a lease or deletion approval. Review
the plan again after any later changes. The tool never deletes files.
It scans at most 4,096 top-level entries and 512 entries per run. An
over-limit scan refuses the entire plan. Byte totals count regular
single-link files inside recognized runs, not allocation on disk,
excluded links, or unrelated directories.


## Test the read limits

Run this from the aitools root with Python:

    python -B harnesses/testing/test_toolbox_audit_retention.py -v

The test checks that only the outer records are opened. It also checks
that a 512-entry run can be inspected, but a 513-entry run prevents the
entire plan. It does not test simultaneous writes or authorize cleanup.
