# Cited report source exporter

Turn reviewed, bounded JSON claim and source records into readable Markdown,
escaped LaTeX source, and an exact citation binding record. This is a source-only
formatting utility. It does not compile or render PDF, execute imported content,
authenticate evidence, resolve source file paths, fetch URLs, or publish reports.

## Input

See examples/synthetic-report.json. It is fictional public-facing fixture data
with a reserved example-domain locator, not real evidence. The input's exact
SHA-256 must be supplied independently after human review.

Required fields: schema_version (1), title, author, date, visibility, reviewer,
review_state ("reviewed"), sources, claims. Each source has ID, title, author,
date, locator, page/section, footnote, visibility, evidence_status and the required,
nullable evidence_sha256 key (use null when not supplied). Each claim has ID, heading,
text, source_ids, footnote, visibility and evidence_status. The locator is
HTTPS with userinfo and query prohibited, or a private opaque local_ref token;
it is printed only. HTTPS paths and fragments can still contain credentials,
private identifiers or sensitive tokens: review and redact them before use.
This syntactic check is not a credential detector. The exporter never opens source locators. Claim IDs, source IDs,
citation keys and reference relationships are exact and stable. Missing,
duplicate, unused or wrong-case citation IDs are rejected rather than invented.

Private/public scope is declared by reviewed input. Public reports cannot
contain declared private claims/sources, and public claims cannot cite private
sources. That is not an automatic sensitive-data detector: the reviewer must
redact/classify actual text and metadata before using it. Do not publish
private input, output, receipts or raw exception logs. Evidence status is one
of synthetic, verified or not_verified; verified claims require each cited
source recorded verified with a SHA-256 pin. The tool does not verify that
digest against external source bytes. Recorded status is printed as such.

## Run

Python 3.10+ standard library only, no dependencies to install. Pure render
logic is platform-independent; file export is currently admitted only on
Windows fixed local volumes. Other platform file routes fail closed until
qualified. This is intentionally conservative.

From the utility directory, PowerShell:

    $inputPath = (Resolve-Path 'examples/synthetic-report.json').Path
    $pin = (Get-FileHash -LiteralPath $inputPath -Algorithm SHA256).Hash.ToLowerInvariant()
    # Review the exact fixture, then choose a fresh local folder.
    $out = Join-Path (Get-Location).Path 'example-output'
    python -I -B report_export.py --input $inputPath --sha256 $pin --out $out

Use an independently reviewed expected SHA rather than calculating it from
unreviewed data in production. No existing destination is ever overwritten.
Output paths: report.md, report.tex (fixed template, inline citations,
footnotes and bibliography), bindings.json (claim/source IDs, citation keys
and digest trace), receipt.json (input digest and exact output size/SHA-256).
The hash of receipt.json is printed separately. The binding record hashes
canonical sorted UTF-8 JSON records, not raw byte offsets from the input.

The source exporter is deterministic for identical input bytes. Markdown HTML
and punctuation are escaped; leading/trailing whitespace and math/strike
delimiters (dollar and tilde) are represented as numeric entities to retain
literal text without code-block, hard-break or extension syntax in the source; TeX special characters are escaped and commands
are generated only by fixed trusted template logic. No user raw TeX is
interpreted. UTF-8 text is retained, controls/bidi format/surrogates rejected.
No TeX compiler, bundle, font, package binaries, certificate record, PDF data
or local machine configuration included. This source cannot claim visual
layout, printable PDF, tagged PDF, accessibility, or rendered result.

## Bounds and limits

512 KiB JSON input, at most 128 claims/sources, 16 citations per claim,
bounded individual strings; 4 MiB per rendered source. Strict JSON fields,
duplicate-key rejection, no unrecognized statuses or unreviewed input. Verify
input SHA before creating the output, create fixed ordinary files exclusively,
flush, re-read and hash them. Link/reparse/hardlink checks and Windows fixed
local-drive checks reject obvious unsafe paths. This is not a hostile
same-user filesystem race/ACL/identity boundary; use only an explicitly
reviewed private ordinary output parent. Failed partial output is preserved,
not retried or deleted automatically. Do not assume a formatting receipt
verifies actual evidence, permissions or release readiness.

## Tests

    python -I -B tests/test_report_export.py
    python -I -B -O tests/test_report_export.py

Synthetic fixtures only. Includes Unicode/ampersand/long-reference/source
escaping, unsafe raw TeX, exact binding, strict input/citation/visibility
checks, leading/trailing whitespace and math/strike delimiter escaping, required nullable
digest, locator interpretation limits, public fixture, no execution imports, input hash
and no overwrite, hardlink rejection and restricted output names. Non-Windows pure validation
runs, file export explicitly refuses; Windows-native file fixture tests are
skipped there by design. No real product or source material involved.

## Attribution and licensing

Newly authored source, tests, fixture and documentation derived from a
synthetic engineering report-export experiment developed for Sean Shaffer's
tooling. No third-party code, source evidence, private project records,
compiler, runtime, fonts or package files incorporated. Uses Python's
standard library without vendoring; LaTeX syntax/package references are
interoperability instructions, not packaged code. Inspired by reviewed
stage-based workflows and the Interpretable Context Methodology; not an
official implementation or claim of conformance to every ICM requirement.

MIT applies to these newly authored candidate files only (see LICENSE).
User input/output content and any separately installed software/resources
retain their own rights and licenses. This is an inert source-only review
candidate; no publication or release approval implied.
