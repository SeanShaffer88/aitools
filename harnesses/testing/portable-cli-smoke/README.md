# Fixed portable CLI smoke checks

This optional harness compares a reviewed executable with small synthetic cases
for DuckDB, rumdl, fq, OxiPNG or StyLua. It never downloads, installs, changes
PATH globally, starts a VM or searches a real repository. It does not accept
arbitrary CLI flags, SQL, jq expressions, project paths or user content.

## Run

Runtime: Windows 11 x64 only (64-bit Python 3.12+). Linux only runs the pure harness tests.
The OxiPNG case also needs an existing Pillow installation for
independent decoded RGBA comparison. Obtain the executable from its official
publisher and independently verify the release provenance and SHA-256 first.
Only the exact reviewed Windows x64 release identities below may run. Provide
the absolute executable path, the matching **executable** SHA-256 (not its ZIP
hash), and an absent absolute scratch directory under an ordinary existing
parent that you own. Example (replace both placeholders):

```powershell
python harnesses/testing/portable-cli-smoke/check.py --tool oxipng --exe C:/tools/oxipng.exe --sha256 <64-hex-executable-sha256> --scratch C:/scratch/png-qualification
```

| Tool and exact Windows x64 release | Reviewed executable SHA-256 |
| --- | --- |
| [DuckDB 2.0.1](https://github.com/duckdb/duckdb/releases/tag/v2.0.1) | b2b1e558a07c2a5978d01b52b1738b1573019b79b701e497a1a11631324cd924 |
| [rumdl 0.5.0](https://github.com/rvben/rumdl/releases/tag/v0.5.0) | 5c58407ccbe9dc97481087052a37302ba252280dfb01caae606243700ba50923 |
| [fq 0.18.0](https://github.com/wader/fq/releases/tag/v0.18.0) | a1c9b2076844cecb86233c5a202179676d636753377bf6a9ff17dac6b7b140cf |
| [OxiPNG 10.2.1](https://github.com/oxipng/oxipng/releases/tag/v10.2.1) | 35ae3980ab831af64f4aecc98f69b81bfa146fa750a61d17ebbb12520128cbc8 |
| [StyLua 2.7.0](https://github.com/JohnnyMorganz/StyLua/releases/tag/v2.7.0) | 63fdde17f1f1d8bf15787d3b428087777def5d26c6389518451bcfc37655d102 |

An unrelated executable with its own matching hash is refused; a new version
needs separate provenance review, qualification and a reviewed source change.
The list is not a general executable dispatch feature.

Other tool IDs: duckdb, rumdl, fq, stylua. All cases use only generated files
inside the new scratch directory. On success, report.json records binary hash,
case exit statuses, duration, collected output sizes, synthetic input and
output hashes. It does not record raw subprocess output, commands, absolute
paths or private data. Exit 0 means the fixed checks passed; exit 1 means held;
argument parsing errors use exit 2. Failed scratch is preserved, and the harness
does not overwrite or delete an existing path. Use a different unused scratch
directory after reviewing a failure.

## What the cases establish

| Tool | Fixed cases |
| --- | --- |
| DuckDB | Local synthetic CSV/JSON/Parquet read/write, sums, external access and extension settings, out-of-scope synthetic local read refusal and locked setting refusal; one thread, 128 MB configured memory. |
| rumdl | Valid Markdown, two diagnostic IDs, inert fenced example with code-block tools disabled, missing file; no cache or fix. |
| fq | Tiny generated PNG metadata including independent CRC oracle for a corrupted PNG; typed and truncated JSON; fq may successfully parse corrupt data, which is not integrity proof. |
| OxiPNG | Generated RGBA and indexed transparency, full decoded RGBA equality including hidden color, one synthetic text metadata field, unchanged input, new output only; one thread, no alpha rewrite or strip. |
| StyLua | Lua 5.1 check/verify, unformatted proposal, malformed and newer-syntax refusal, missing file; no formatting writes, one thread. |

Each root invocation has explicit argv, no shell, restricted environment, 25 s
deadline (plus bounded cleanup), 64 KiB combined collected output cap, and
ordinary file checks. Output files are capped when inspected; this is not OS
disk or memory quota enforcement. The harness checks unchanged existing
synthetic bytes, expected new files only and final executable hash. Do not run
unknown or hostile executables: this is **not a malware sandbox**, does not
guarantee zero network, does not contain every descendant, and cannot establish
runtime security, release readiness, universal file-format integrity, metadata
preservation, performance, license compliance or compatibility with other
versions/platforms. Use a separately approved disposable isolated environment
for untrusted tests. Windows 11 x64 is the only admitted runtime platform.
File identity rechecks reduce accidental drift but do not prove resistance to
a hostile concurrent filesystem race. Enumeration denial holds the check.

Official sources and license references: [DuckDB](https://github.com/duckdb/duckdb),
[rumdl](https://github.com/rvben/rumdl), [fq](https://github.com/wader/fq),
[OxiPNG](https://github.com/oxipng/oxipng), [StyLua](https://github.com/JohnnyMorganz/StyLua).
This harness includes none of their binaries or third-party source.

Unit tests (no third-party CLI invocation):

```sh
python harnesses/testing/portable-cli-smoke/test_check.py
```