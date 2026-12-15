# Prep Cache

Prep Cache makes a sorted index from synthetic fixture lists. A second run can
reuse the index when each input byte and preparation option matches the first
run. This tool requires Python 3.9 or later. It does not run tests or commands.

## Try it

From the repository root, run:

    python tools/testing/prep-cache.py --root fixtures/testing --source prep-cache-synthetic.txt --case lower

The first run reports a cache miss. It returns an index with three identifiers:
dust, moss, and seed. Run the same command again for a hit. Add --rebuild
to make a new index from the source, even if the cache has a valid entry.
Use --source again to add another file. Option order does not affect the
index or the key. The case option is either preserve (default) or lower.

The key includes the schema, generator version, operating-system platform
identifier, case option, and the SHA-256 of each named source file. The tool
reads and hashes the input files on every run. Only the preparation result
is reused. This example is small; no speed improvement was measured.

## Limits

- Use a trusted local directory that you control. Do not use a shared or
  concurrently edited directory. This tool is not a filesystem sandbox.
- Use only synthetic identifiers, one per line. Letters, digits, hyphens,
  and underscores are permitted. Do not use secret values or production data.
- Each source must be a relative .txt file. The limit is 16 sources, 64 KiB
  per source, and 512 distinct identifiers per source.
- The tool uses only the dedicated .prep-cache directory below the supplied
  root. It rejects links, junctions, parent traversal and special files.
- It validates each entry's schema, key, index shape and SHA-256. The digest
  detects damage but does not authenticate a cache writer. A writer who can
  alter both the index and its digest can forge a result. To get fresh output,
  use --rebuild in a trusted workspace.
- A damaged ordinary entry is ignored and replaced. An unsafe path is refused.
  Entries have a 2 MiB read limit. If the cache directory already has 64
  entries, a new index is returned without saving it. Use a new workspace or
  remove the dedicated local cache after inspection. The tool does not evict.
- Do not cache pass/fail results, release decisions, binaries, or device
  evidence. A hit does not verify product behavior. Run the check each time.

Run the synthetic test suite:

    python harnesses/testing/test_prep_cache.py
