# Failure Brief

Use this local tool to find the first recognized diagnostic in a failed
GateRunner step. It reads two files. It does not run commands or change files.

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

## Limits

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
