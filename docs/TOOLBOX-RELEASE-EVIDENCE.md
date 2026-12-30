# Match release evidence to its saved receipt

First use the existing Project Desk `receipt` command to verify the
candidate and each Windows scenario. Save its JSON output. The companion
below does not recalculate scenario results. It checks that the approved
report, staged package files, and evidence behind its references have the
same bytes that were reviewed.

Create a private policy with the reviewed full commit SHA, the saved
report's SHA-256, the IDs from the real release checklist, and each
reviewed evidence file's SHA-256. For example:

    {
      "schema": 1,
      "candidate_sha": "<full commit SHA>",
      "report_sha256": "<saved Project Desk report SHA-256>",
      "required_checks": ["clean-install"],
      "evidence": {
        "install-result": {"file": "install-result.json", "sha256": "<reviewed evidence SHA-256>"}
      }
    }

The policy check IDs must match every scenario in the saved report.
The evidence key must equal the Project Desk observation's evidence
reference. Use distinct flat evidence file names. Keep the report and
policy outside the artifact folder.

    python -B tools/testing/toolbox-release-evidence.py --policy policy.json --report report.json --staged-root staged --evidence-root private-evidence

Exit 0 means the named records and bytes match. Exit 1 means an input
was missing, invalid, stale, or mismatched. A failed, skipped, or missing
required observation never passes. The report contains counts, not paths,
hashes, or log contents.

This check does not run builds or tests, authenticate a signer,
determine if the required check list is complete, or prove that unsigned
records accurately describe test execution. It does not set a release
gate or publish anything. Review the underlying evidence and retain all
manual gates. Use stable local folders; the result is not a publication
lease. Limits: 128 artifacts, 128 scenarios, 128 evidence files, 2 GiB
per artifact, 64 MiB per evidence file, and 4 GiB combined. Links and
nonportable names are refused.

For a release handoff, use the exact current candidate SHA and separate
required IDs for hosted and native checks. A passing hosted build cannot
fill an absent native receipt, and a matching report for an old candidate
cannot count for the current candidate. The test suite includes synthetic
negative controls for both boundaries.

When the sequence itself matters (installation, first window, actual
editor readiness, normal close), use the optional ordered observation
mode of [status replay](TOOLBOX-STATUS-REPLAY.md#optional-ordered-release-observations-v2).
Inspect actual project-specific receipts first; this helper still only
compares approved bytes and declared scenario results.
