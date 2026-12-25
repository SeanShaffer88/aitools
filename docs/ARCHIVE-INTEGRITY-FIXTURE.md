# Synthetic archive integrity fixture

Use this offline standard-library Python 3.12+ tool to prepare and check
small, fixed test archives for an extractor that **publishes a new folder
only after every selected member succeeds**. It does not call the extractor,
read arbitrary archives, or change an original. ZIP and CBZ are separate
profiles. The CBZ fixtures contain two original 1×1 RGBA PNG images, not
production comic pages.

## Fixed case matrix

| Case | Input | Expected reported outcome |
| --- | --- | --- |
| valid-store | Two tiny, valid Store members | done |
| valid-deflate | Two tiny, valid method-8 members | done |
| crc-store | Last member's recorded CRC differs by one bit | failed |
| crc-deflate | Same CRC discrepancy with method 8 | failed |
| short-store | Last member's declared size two bytes smaller than its payload | failed |
| long-store | Last member's declared size two bytes larger than its payload | failed |
| directory-data | ZIP only: a directory entry has nonempty payload | failed |

The generated archives are far below 4 KiB. Method 8 uses a deterministic
one-block raw Deflate stream (stored block); this tests the decoder path,
not compression efficiency. No path traversal, device names, bomb payloads,
encrypted archives, or user-provided archive bytes, sizes or member names
are generated. All fixture bytes and hashes are reproducible across
platforms. There is no arbitrary mutation command.

## Create and review

From the repository root, choose an **absolute, new** local scratch root
whose parent already exists. Example for Windows (choose your own path):

```powershell
python -I -B tools/testing/archive-integrity-fixture.py create --profile zip --root C:\qa\archive-fixture --json
```

Example for Linux:

```bash
python3 -I -B tools/testing/archive-integrity-fixture.py create --profile cbz --root /tmp/archive-fixture --json
```

The root must not exist. The tool never reuses, deletes or overwrites a
root. A creation failure can leave an incomplete scratch fixture; select
another new directory for another run. The layout is:

```text
<root>/manifest.json
<root>/<case>/input.zip          # input.cbz for CBZ profile
<root>/<case>/out/occupied/keep.txt
```

The manifest is a generated exact schema-1 contract: profile, fixed case
IDs, relative archive and output locations, archive size and SHA-256,
expected status, and expected member names, sizes and SHA-256 for valid
cases. The sentinel path and hash are fixed. The checker reconstructs the
exact expected contents from its built-in contract and compares the
generated manifest bytes; it never trusts supplied manifest paths.

## Run your separately reviewed extractor

Use your project's existing harness or a reviewed command to run each
case once. Give it that case's input and existing `out` directory. The
extractor must publish each successful extraction into a single new child
folder, not directly into `out`; negative cases must publish no folder
or file. In both cases it must preserve the occupied folder and file,
original archive, and leave no partial outputs in `out` or sibling entries.
The new folder name may be any one ordinary ASCII component of 1–64
characters, letters/digits followed by letters/digits/dot/underscore/hyphen,
not ending in a dot or matching the occupied name. Valid ZIP output contains
`first.txt` and `last.bin`; valid CBZ output contains `001.png` and `002.png`.

After running, record the **actual** normalized status for every case in
`<root>/receipt.json`. Use a schema-1 object with exactly `schema` and
`cases`; each case has exactly `id` and `status`.
The [schema](../fixtures/testing/archive-integrity/receipt.schema.json) and
[ZIP example](../fixtures/testing/archive-integrity/zip.receipt.example.json)
illustrate the syntax. The example has synthetic expected values, **not an
execution receipt**. Do not copy the expected statuses as if they were
observed outcomes. For CBZ, omit `directory-data`. Each case appears once;
status is `done`, `failed`, or `canceled` as reported by the actual
target. A canceled status is recorded but does not satisfy this matrix.
No paths, raw logs or secrets belong in the receipt. Keep the reviewed
target identity, invocation, actual exit and logs separately.

## Independent output check

```powershell
python -I -B tools/testing/archive-integrity-fixture.py check --profile zip --root C:\qa\archive-fixture --json
```

The check only reads bounded ordinary files and fixed trees in this
fixture. It does not create outputs or repair a failed run. For each case,
`reported_status_matches` is a comparison of your declared receipt status
with the expected status; `filesystem` separately records `verified`
(valid result tree and bytes), `unchanged` (no result, source and sentinel
intact), or `mismatch`. These are independent of the application's claims.
A successful check requires both. Links, junctions/reparse points, hardlinked
files, extra entries, mutated originals/sentinels/output bytes, missing
members and residual folders are refused. Root/child names and file content
are bounded (16 entries per inspected directory, 4 KiB archive or output
file, 16 KiB manifest/receipt), and the JSON never echoes supplied paths,
raw file content or unexpected names.

Both commands emit schema-1 JSON on stdout; `--json` is accepted
explicitly. Exit 0 means create succeeded or the check found no discrepancy;
1 means a check mismatch (including missing expected layout or extra
entries); 2 means invalid arguments/receipt, unsafe creation or I/O error.
The `counts` and `findings` array contain fixed codes with known case IDs
or null for whole-root findings. A failed creation does not remove any
partial scratch files.

## Verification limits

This is a post-run fixture checker, not an extractor, command runner, security
sandbox, or proof of how an application reported its status. Use only a local
disposable test tree under the operator's control, with the target stopped
before checking. It does not establish historical file identity, detect a same-byte
replacement, compare historical timestamps, ACLs or alternate data streams,
or provide an execution trace. The check itself performs no writes; OS
reads can update file access times. Windows Python 3.12 reports creation
time as path-stat ctime but metadata change time as handle-stat ctime;
the checker compares the common volume/file identity and birthtime, then
compares full metadata snapshots separately within each API. Missing or
zero Windows file identity is refused. See [CPython 3.12.10 path stat](https://github.com/python/cpython/blob/v3.12.10/Modules/posixmodule.c#L2139-L2148)
and [path/handle file identity conversion](https://github.com/python/cpython/blob/v3.12.10/Python/fileutils.c#L1108-L1178). It does not guard against a hostile
concurrent writer, prove local filesystem type, trace writes elsewhere,
prove transient staging or power-loss atomicity, validate arbitrary/malicious
ZIP formats or CRC
collisions, detect hidden bytes beyond a decoder's declared-length cutoff,
or qualify native Windows permissions/UI/installer/release behavior. It
does not replace the target project's own tests or a real native gate.

Run the synthetic tool regression suite:

```bash
python3 -I -B harnesses/testing/test_archive_integrity_fixture.py -v
```

The suite simulates output receipts and tests the tool's independent reads;
it does not execute or qualify any product.
