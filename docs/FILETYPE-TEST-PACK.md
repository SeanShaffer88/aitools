# FileTypeTestPack 0.1.0 preview

Generate a small original synthetic fixture corpus and verify the exact bytes and independently checked properties. No source user files are needed. **Original core: 12 positive and six deliberate negative cases**: PNG, PDF, text, CSV, JSON, ZIP and WAV. The opt-in structured profile adds ten positive and four deliberate negative cases for TSV, XML, HTML, INI and SQLite. This is a developer test tool, not a general converter, viewer, malware detector or proof that an application supports every variant of a format.

## Quickstart

Use Python 3.12+ on the supported Windows 11 x64 workbench. The core recipes are standard-library Python. Original core source/regression tests passed hosted Linux; the expanded structured/MCP lane needs its own hosted checks, and macOS has not been qualified. The independent external executable pins remain Windows-specific. Select a new child under an existing dedicated local scratch directory outside the source repository and user home. Run from the repository root. These examples use a scratch path you own, not an existing pack:

```powershell
python -I -B tools/testing/filetype-test-pack.py list --profile all
python -I -B tools/testing/filetype-test-pack.py describe png-red
python -I -B tools/testing/filetype-test-pack.py plan --scratch-root <scratch> --name example --profile all
python -I -B tools/testing/filetype-test-pack.py generate --scratch-root <scratch> --name example --profile all --approve-plan <plan_sha256>
python -I -B tools/testing/filetype-test-pack.py verify --scratch-root <scratch> --name example --manifest-sha256 <manifest_sha256>
```

Use `--select png-red,pdf-vector` for exact IDs from `list`, optionally `--profile core` (default), `negative`, `structured` or `all`. `structured` includes both positive and negative cases in a separate folder; `all` now selects 32 cases, while explicit original IDs and the core/negative manifests are byte-identical to the initial preview. Output is bounded JSON. `plan` never writes; the hash binds the selected recipes, exact manifest bytes, local scratch directory identity and destination name. Generation reserves a **new** child, writes only fixed catalog paths with exclusive creation, checks bytes, then writes the canonical manifest as the completion marker. A partial directory from cancellation/failure may remain, with no valid completed manifest; explicitly choose another new name. Nothing is automatically deleted or overwritten. `verify` requires the caller's exact manifest digest, validates the whole contract against the shipped catalog, and rejects extra/missing/tampered paths, files, unsafe links or a changed manifest. It does not scan arbitrary file collections.

## Opt-in structured data and documents

```powershell
python -I -B tools/testing/filetype-test-pack.py list --profile structured
python -I -B tools/testing/filetype-test-pack.py plan --scratch-root <scratch> --name structured --profile structured
python -I -B tools/testing/filetype-test-pack.py generate --scratch-root <scratch> --name structured --profile structured --approve-plan <plan_sha256>
python -I -B tools/testing/filetype-test-pack.py verify --scratch-root <scratch> --name structured --manifest-sha256 <manifest_sha256> --oracle independent
```

The additive manifest schema retains version 1 and all original record shapes and bytes. The older preview refuses unknown structured IDs; do not try to reinterpret these fixtures as original core cases. New profiles use the existing no-overwrite ownership and exact canonical manifest/recipe verification, including held Windows input paths before parsing. All structured cases use standard-library readers, no external application or browser, and exact fixed inputs. Their MIME is a declared family, and their signature is a bounded leading-byte check (XML declaration, HTML doctype, SQLite header, or UTF-8 text), not a general detector.

| Family | Positive | Negative | Independent properties |
|---|---:|---:|---|
| TSV | 2 | 1 | Strict tab-delimited CSV reader, quoted tabs/newlines, leading zeros, BOM, empty fields, malformed quote refusal. |
| XML | 2 | 1 | ElementTree parses UTF-8 namespaces/entity text and UTF-16LE BOM/declaration, exact elements/attributes, malformed nesting refusal. No DTD or external entity fixture. |
| HTML | 3 | 0 | HTMLParser reports exact declaration, tags, text, entity decoding and local anchor. Parser-only, not HTML conformance, layout, scripts or browser rendering. No malformed HTML rejection claim (HTML parsers tolerate errors). |
| INI | 2 | 1 | Strict ConfigParser, literal strings, case-distinct keys, empty value, BOM and duplicate-key refusal under this declared dialect. Key/value pairs are arrays rather than case-colliding JSON object keys. No interpolation. |
| SQLite | 1 | 1 | Actual in-memory SQLite deserialize, integrity, page size, exact table and typed rows, truncated database corruption refusal. Missing reader is not-run. Other SQLite errors are failures, never successful rejection. |

The SQLite fixture is two 512-byte pages frozen from original in-memory SQL generation on SQLite 3.53.4. The fixed SQL and `regenerate_sqlite_for_provenance()` are in `filetype-structured-recipes.py`; its original output SHA-256 is `c9ff5792fb05dcbf60c91c49e60a5eff3a9ad4913bed3829b39aee57ca77d5b0`. The normal fixture builder reconstructs those bytes from explicit offset/hex runs, so later SQLite writer versions cannot change the fixture. The test verifies reproduction on the declared generator version and deserialization on the actual local reader. No caller SQL, disk database, extension load, view, trigger, network, or arbitrary query. SQLite enumeration and reading are fixed static statements; `trusted_schema=OFF` and `query_only=ON` are set. The truncated case preserves the header; it is not a playable or executable sample.

Markdown rendering, RTF, Office/OOXML, ODF and other structured documents remain pending independently qualified genuine writer/reader pairs. Do not label a text file with an unsupported extension and claim format validity.

## Actual validity and independent oracle checks

By default generation/verification proves bytes only. Manifest positives are `valid-structural-only` until an independent validator receipt records `valid-verified`. Negatives are `intentional-invalid`; recognizing the signature while rejecting the parse is a correct result. MIME/format on a negative case describes the intended test family, not a detection claim. Expected and observed coarse signatures are separate; `text` means UTF-8-decodable bytes, not a unique TXT/CSV/JSON format signature.

Run `verify ... --oracle independent` to perform independent semantics. Install-free textual/CSV/JSON/ZIP/WAV readers use Python standard library, separate from the fixed-byte writers. PNG uses optional existing Pillow and verifies then decodes exact pixels. PDF requires qpdf structural/page count plus Poppler vector rasterization (dimensions and red/white sample pixels); PDF text extraction is not qualified. ZIP also requires 7-Zip test; WAV also requires ffprobe stream identity, length, channels/rate; internal PCM samples verify the known non-musical tone or silence. WAV test signal is 0.1 s, mono 8 kHz PCM, an isolated repeated non-musical 1 kHz sine approximation or silence. No songs, samples, external assets, or executables are present in the fixture data. PNG/ZIP recipes reuse the fixed original archive integrity generator; no duplicated implementation.

For the external checks, select explicit full paths to already installed reviewed Windows executables using `--qpdf`, `--pdftoppm`, `--sevenzip` and `--ffprobe`. Only the exact known executable names and SHA-256 pins in source can run; no custom commands, network downloads or PATH search. Current reviewed identities: qpdf 12.4.3, Poppler pdftoppm 26.11.0, 7-Zip 26.06 and ffprobe 9.1; actual Pillow version is captured. Use trusted existing installations; the executable is read-held during processing, but its digest does not authenticate all vendor DLLs. Oracle files inside the scratch root or source checkout are refused. Other versions/platforms are not approved external oracles yet. A missing required oracle returns not-run. Example:

```powershell
python -I -B tools/testing/filetype-test-pack.py verify --scratch-root <scratch> --name example --manifest-sha256 <manifest_sha256> --oracle independent --qpdf <approved-qpdf-exe> --pdftoppm <approved-pdftoppm-exe> --sevenzip <approved-7z-exe> --ffprobe <approved-ffprobe-exe>
```

This runs fixed read-only parsers only, with an output cap/timeout and minimal subprocess environment; never executes the samples, invokes arbitrary commands, extracts archive members to disk, or opens a viewer. On Windows ordinary input ancestor handles request no-delete sharing, and exact generated file handles request read-only sharing through immediate length/hash/catalog-byte/signature revalidation, both internal and external parser calls, and final readback. Output parent handles and directory identity rechecks guard creation and readback. A native MCP root-replacement regression showed Windows may still allow a directory rename; the adapter detects the changed identity and refuses the former approval. These are cooperative ownership and byte checks, not proof that all renames or hostile same-user races are prevented. Reparse points, nonlocal drives, junction/symlink aliases, hardlinks, root/parent escapes, existing names and case aliases are refused. The remaining threat of hostile same-user path/tool/DLL manipulation is not a security sandbox. On POSIX the existing no-follow/readback and exclusive creation plus before/after identities are used; hostile parent-race protection and native qualification are pending. No arbitrary writes: new child under selected scratch only, fixed finite files and output caps (64 KiB/file, 512 KiB total, actual corpus much smaller).

Exit codes: 0 requested action/check complete; 1 mismatch; 2 invalid/refused/I/O; 3 required semantic oracle not-run; 4 cancelled, partial pack may remain. Verification never changes generated files. Keep independent receipt separate from deterministic manifest. Manifest structural schema is `tools/testing/filetype-test-pack-manifest.schema.json`; runtime validation additionally compares every field and exact canonical bytes to the known recipe contract (including duplicate keys, paths and hashes). No public claims are generated from missing receipts.

## Coverage

| Family | Positive | Negative | Verified properties |
|---|---|---|---|
| PNG | Red opaque, cyan alpha | CRC error, PNG-named text | 1x1 size, exact RGBA, parser rejection |
| PDF | Vector page | Incomplete PDF | qpdf check/page count, Poppler 200x100 render/red rectangle and white background |
| TXT | ASCII, UTF-8 BOM+CRLF, empty valid file | — | Encoding and exact lines |
| CSV | Quoted comma/multiline/leading zeros | Broken quote | Exact parsed rows and rejection |
| JSON | Typed values | Truncated | Exact parsed values and rejection |
| ZIP | Stored, fixed deflate | Incorrect CRC | Fixed member names/contents/method, archive test, corruption rejection |
| WAV | Known tone, silence | — | PCM samples, peak, count, codec/stream/rate/channels |

Newly created fixture content is original synthetic data and dedicated to the public domain under CC0-1.0 to the extent applicable; ZIP fixtures retain the existing archive-integrity fixture MIT license. For CC0 content, the copyright holder waives copyright and related rights to the extent legally possible, with a worldwide royalty-free license where waiver is ineffective. Tool source follows repository MIT license. No third-party fixture content or media is redistributed. Existing external reader software remains under its own license and is not bundled. Future profiles should add genuine file types and independently tested properties; no legacy office, cloud pointer, iWork, video, executable, or full 67-extension coverage claim in this first preview.

The optional [local stdio MCP adapter](FILETYPE-TEST-PACK-MCP.md) uses the same typed core for catalog, plan, expressly approved generation, and byte-only verification of a live-process-owned pack. Independent semantic oracles remain separate CLI checks.

## Source checks

```powershell
$env:FILETYPE_TEST_SCRATCH = '<dedicated-existing-scratch>'
python -I -B harnesses/testing/test_filetype_test_pack.py -v
```

CI uses `RUNNER_TEMP` if suitable and an ordinary system temp root otherwise; local Windows users must select a dedicated scratch directory outside their home and repository. Tests cover deterministic repeat bytes, actual CLI, malformed and valid expected properties, stale/changed plans, existing output/collisions, tamper/unknown file, duplicate manifest keys, hardlinks/links, Windows held handles, cancel before/after reservation, concurrent writers, unavailable oracle and unknown executable refusal. Optional symlink test is skipped if the OS refuses symlink creation. No sample execution or external oracle process in the regression harness itself; the actual independent-tool CLI run is separately recorded in the private qualification folder. Original core hosted Windows/Linux tests passed. The expanded combined source still requires its own hosted checks before merge; no physical product test, release publication or installation is implied.
