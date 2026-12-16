# Inspect the Toolbox worker cache

Run this read-only command with the worker manifest, an absolute project path,
and an absolute cache path outside the project:

    python -B tools/testing/toolbox-cache-inspect.py work.json --root PROJECT --cache-dir CACHE

The report counts recognized entries. **Usable** means an intact, supported
worker result matches a current cache key for the selected inputs, tool and
interpreter. It is not a new check or a release result. **Stale** means an
intact record does not match any current key for this manifest. It can still
belong to another manifest, so do not delete it based on this report.
**Corrupt** means invalid under the known schema. **Unknown** includes other
file names, unsupported schema versions, linked files, and unavailable files.

The tool scans at most 256 entries and reads only bounded worker JSON records.
If there are more entries or project inputs change, it returns status 2 and
withholds the counts. It never purges, rewrites, or executes checks. No file
names, project paths, cached result details, or content appear in the report.
Run this on a private, trusted, idle cache. The report is an observation, not
an atomic snapshot or a defense against someone changing the cache.
