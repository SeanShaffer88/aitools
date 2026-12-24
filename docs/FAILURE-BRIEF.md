# Failure Brief

Use this local tool to extract a bounded view from saved gate evidence.
It can find the first recognized diagnostic in a failed GateRunner step,
or show selected pointers into a saved SoftGate, GameGate or OpsForge JSON
report. It does not run commands or change files.

## Run the synthetic example

```text
python tools/testing/failure-brief.py --run fixtures/testing/failure-brief-run.json --log fixtures/testing/failure-brief-progress.txt --revision acbdef0123456789acbdef0123456789acbdef01 --format json
```

Use Python 3.10 or later. Use `--help` for options. For real work, give it the
JSON output and the UTF-8 stderr progress log from the **same** GateRunner
`run --json` invocation. Save each stream to a separate file. Do not include
other terminal output. If more than one step failed, use `--step` with the exact
name. The summary gives a 1-based line number in the original progress file.
If no known diagnostic matches, it reports that explicitly. A timeout can
have no diagnostic.

Supply the full source SHA from trusted build evidence. The tool checks its
format. It does not infer the revision from log text, check it in Git, or prove
that the files came from that revision. It checks the step headers and
failed-step markers against the JSON result. It cannot establish authenticity.

## GateRunner mode limits

- Only GateRunner v1 results, UTF-8 or UTF-8 with BOM, and LF or CRLF logs.
  Color/control sequences, mixed runs, malformed files and oversized inputs
  are refused. The JSON limit is 256 KiB; the log limit is 4 MiB; a log line
  can have at most 16,384 characters.
- Extraction recognizes some Rust, MSBuild/C#/C++, Python and test-runner
  diagnostic forms. It does not diagnose root cause or return a stack trace.
- The tool clips the excerpt and removes the suffix from the first known
  credential marker. This can hide useful context. It can miss custom,
  encoded, split or unmarked secrets, personal names and file paths. Review
  every brief before sharing. Do not upload raw logs as part of this workflow.
- Exit 0 means the tool made a brief, not that a test passed or a release is
  ready. Exit 1 means it could not use the input. Exit 2 means invalid options.

```text
python harnesses/testing/test_failure_brief.py
```

The harness measures raw and brief bytes on a synthetic run. It is not a
measurement of model token use.

## Saved gate report view (opt-in)

Run the selected gate normally and save its complete JSON stdout, stderr,
actual process exit, source identity and SHA-256 of the saved JSON bytes.
Then call the same tool with the saved report; for example, using the
SoftGate synthetic layout example's captured stdout:

    python -I -B tools/testing/failure-brief.py --report <saved-json> --report-kind softgate --report-sha256 <exact-64-hex-digest> --gate-exit <actual-0-1-2> --revision <full-source-sha> --format json

Do not substitute the brief's process exit for the original gate exit.
The supplied exit and revision are caller-reported evidence; the digest
checks the exact provided bytes, not provenance. SoftGate and OpsForge
report an "ok" Boolean, which distinguishes pass from nonpass, not 1
from 2; both nonpass codes must be provided honestly. GameGate reports
pass/fail/error separately. Help, incomplete/malformed or oversized
reports, invalid finding counts and mismatched status or SHA are refused.

The report remains unchanged on disk. The strictly validated envelope
and finding rows are bounded to 16 MiB and 10,000 rows (1,024 OpsForge).
All rows are checked, even those omitted. The view is at most 20 rows
and 8,192 bytes; it lists the report SHA, reported exit and
findings_total/shown/omitted (counts of **reported rows**, not exhaustive
findings on exit 2 or an evaluation cap), then the first rows in original
order. The reported_evaluation_complete flag is inferred from the supplied
original exit (true for 0/1, false for 2); it does not prove the actual run
completed or evaluated everything. reported_counts includes only a fixed
allowlist of generic numeric gate counts; reported_counts_omitted counts
other keys, which remain available in the raw report. Use each zero-based index in the complete report's findings array to
retrieve the exact row. It does not rank severity or recompute a gate.
Messages, optional payloads and symbol/node/rule text are deliberately not
emitted: even a simple identifier or node name may itself be sensitive, and
the exact report SHA and index already resolve the original file/node row.
Only bounded, ordinary relative paths may be shown, and location_omitted
indicates withheld location information. Even selected relative paths
and codes can identify a private project; review before sharing.

A view exit of zero means extraction succeeded, never a gate pass;
exit 1 rejects the saved data, exit 2 rejects invocation. A valid view of
a failing gate retains that gate's nonzero reported exit. Omitted
findings still count, and an absent/invalid view is not a pass.
Keep complete reports and stderr locally; the view is for choosing a
small next read or repair, not replacing evidence or required native tests.
The existing GateRunner mode and output are unchanged.

The same automated Failure Brief suite covers large synthetic reports,
omitted-row validation, malformed inputs and the actual gate fixture
commands listed in the scoped instructions.
