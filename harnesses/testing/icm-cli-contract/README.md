# Synthetic CLI handoff contract

A small standard-library Python harness for a CLI implementing the documented `icm-preview-v1` protocol. It creates fictional workflow inputs, checks exact context and receipt identity, requires wrong-digest refusal, and compares synthetic directory entries and file bytes before/after. The resource decision example is a separate pure simulator. This is **not** a production release gate, a security sandbox, general ICM conformance suite or resource measurement.

## Run

Use Python 3.11+ on a reviewed local machine. The compatible executable must be independently reviewed, explicitly authorized and pinned by SHA-256. The fixture parent must be an existing approved local test folder, not a project, personal data folder, mapped/remote location or shared root. Use absolute canonical paths. No shell or arbitrary command templates are accepted.

```text
python synthetic_cli_contract.py --exe <trusted-local-executable> --sha256 <64-hex-digest> --fixture-parent <approved-test-directory> --protocol icm-preview-v1
```

Successful output is a compact path-neutral JSON summary. Exit 0 means all checks passed for that synthetic fixture; exit 3 means a HOLD. No real release, execution admission or external resource decision is implied. All successful and failed fixtures are retained in the chosen private test folder for local review. `--keep-fixture` is accepted only for compatibility; it no longer changes behavior. Review the newly created `cli-contract-*` directory and remove it manually when no longer needed. Never delete unrelated files or share generated fixtures or diagnostics without separate review.

## Protocol

The harness constructs a fixed fictional record, workflow routing files, current and stale skill metadata, and a synthetic preview request. The request explicitly permits only the generated fixture filenames. The CLI receives these exact argument patterns (placeholders represent fixture-derived values):

- `<exe> --root <fixture> --json context --query "Planned check" --project example --stage stages/01-check/CONTEXT.md`
- `<exe> --root <fixture> --json cache-preview --request watch-request.json --enable-preview --path records/example.json --sha256 <digest>`

Context must return exit 0 and `status: PASS`, selected current ID, exact digest and exact selected section, and reject the stale revision. Preview must return exit 3 and `status: HOLD`, a `SYNTHETIC_PREVIEW` HOLD finding, current observation with positive integer generation, no pending or paused state, and `cache_closed: true`. Correct digest requires exact path/hash/generation and `parse_state: ok`. Incorrect digest requires explicit `results.exact: null`; missing or malformed result fails closed. Any unexpected stderr, invalid JSON, duplicate key, nonfinite number, excessive output or timeout holds. Unsupported protocol must not be treated as success. A compatible CLI may have additional report fields, but all checked fields are required.

Example summary (illustrative, not output from a particular product or release):

```json
{"protocol":"icm-preview-v1","scope":"synthetic_only","actual_cli":{"context_pin":"PASS","stale_revision":"PASS","exact_receipt":"PASS","wrong_digest":"PASS","fixture_entries_and_bytes":"PASS"},"simulated_policy":{"ready":"PROPOSE_ONLY","held":"HOLD","missing":"HOLD"},"production_admission":"NOT_TESTED"}
```

Mocked tests use `mock_cli`, never `actual_cli`, in their summary. The simulated policy function only proposes checks for a fresh, explicitly true observation; held, missing, malformed or stale observations return HOLD. No actual resource discovery or orchestration is performed.

## Tests

```text
python -B -m unittest discover -s tests -v
python -O -B -m unittest discover -s tests -v
```

The unit tests use fictional input and mocked subprocesses. They verify positive and negative shapes, wrong digest, optimization-safe gates, JSON rejection, output/time-limit diagnostics, fixture roster changes, pin mismatch, hardlink refusal and resource simulator. Symlink test skips when privilege is unavailable. Fake responses verify the harness, not an actual CLI. Actual compatible CLI testing is a separate explicitly authorized local run. Test fixtures have no private data.

## Limits and safety

- Pin hash verifies bytes against a caller-supplied expected digest; it does not authenticate source, authorize use or prevent binary replacement in every race.
- Process timeout: 30 seconds with bounded 512 KiB per output stream, direct child kill on limit. Does not guarantee termination of descendants or sandbox filesystem/network access. Only use trusted reviewed executables; hostile testing requires an external sandbox and process-tree supervisor. A direct child retaining pipe handles can still hold reader threads until process exit. No claim of guaranteed resource footprint.
- Root checks refuse symlinks, reparse entries, hardlinked files, noncanonical path and Windows UNC/device syntax; mapped-drive aliases and hostile concurrent path/file replacement cannot be fully ruled out by portable checks. Explicit local parent review required. No guarantee against filesystem changes between validation and open. This is a trusted synthetic test, not a hostile containment tool.
- Inventory bounds: 128 entries, 12 levels, 128 KiB per fixture file and 1 MiB aggregate. Compares directory entry roster and byte digests only, not permissions, timestamps, observed external side effects, safe reads or all identity changes. Only outputs summarized by the harness are intended as potential public examples; no raw child output or binary pins are printed.
- CLI report values such as cache closure and current observed status are reported behavior, not independent OS proof, race-free freshness or trust authorization. A synthetic fixture can never establish real release readiness. No build, actual resource operation, full runtime test or publication is performed by the simulator.
