# GodotUidCacheAuditor

Read-only Godot UID/import-cache integrity scan. It checks `.uid` sidecars, `.import` source/destination metadata, literal `uid://` references and cache files under `.godot/imported/`.

```powershell
python -m ai_tools godot-uid-cache-auditor C:\Game
```

- `--max-files` defaults to 20,000 (maximum 50,000). File contents are bounded; linked files/directories are not followed.
- `StaleUidSidecar`, `InvalidUidSidecar`, `DuplicateUid`, `UnresolvedUidReference`, missing import outputs and unsafe cache paths are reported with paths.
- `.godot/uid_cache.bin` is treated as opaque binary data and only SHA-256 fingerprinted when it is no larger than 64 MiB.
- `quarantineReport.candidates` lists unclaimed imported-cache files as review candidates. It is a report only: the tool never deletes, repairs, quarantines or moves anything.

UID import/cache formats differ between Godot versions; an opaque UID cache fingerprint is not proof of cache validity. Static UID creation or references formed at runtime are not inferred. JSON output can reveal local paths and resource names; review it before sharing.
