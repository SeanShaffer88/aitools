# Exact consumed-marker roster comparison (read-only data comparison)

An inert Python helper for a narrow artifact lifecycle: a reviewed initial
artifact has one exact small regular marker which the program is documented
to consume on startup. Compare independent complete before/after observations
only after a real admitted run and closure. No scanner, launcher, file writes,
filesystem access, wildcard exceptions, network, or fallback is implemented.
For ordinary immutable release verification, keep your original exact roster
check; do not use this helper instead. A missing marker before launch or an
unchanged marker after launch fails this exact transition contract.

## Data contract

UTF-8 JSON, max 32 MiB per input and 100,000 directory/file entries, single
case-distinct portable ASCII relative paths (including refusal of DOS-device
stems with spaces before extensions), explicit parent directories
(root implicit), exact file bytes and lowercase SHA-256. No symlink/hardlink
row is supported. Callers must independently use their own complete ordinary
held-file scan and reject links, partial/read failures, extra paths, or changes
between observation and evidence capture. This helper cannot establish that
those conditions were met. It accepts already-read bytes only, not user paths.

Roster schema 1: `{"schema":1,"directories":["app"],"files":{"app/ready.marker":{"bytes":1,"sha256":"<reviewed digest>"},"app/payload.txt":{"bytes":4,"sha256":"<reviewed digest>"}}}`.
The after roster has identical directories and all file entries except the
single marker. A singleton marker at the implicit root may leave an empty
postlaunch roster; no other empty initial/after transition can pass. The contract schema 1 has `transition` exactly
`present-to-absent-consumed-marker`, `expected_roster_sha256`, `marker`
(an exact path/bytes/sha256 row of <=4096 bytes), and `source_evidence_sha256`
(an independently reviewed source/doc hash describing this lifecycle).
The caller provides separate independently reviewed contract, before and after
observation hashes, plus raw bytes for each and the initial exact roster.
Do not derive expected hashes solely from unexplained received evidence.

## Usage

Import `compare` from `consumed_marker` and pass the seven named byte/hash
arguments shown in the function signature. The synthetic complete example
in `test_consumed_marker.py` illustrates all inputs using only invented text.
Run `python -B test_consumed_marker.py` to exercise its finite cases. A `Held`
exception means no usable result. Positive result is only exact data equality
with one removal; `execution_verified`, `filesystem_verified`, and
`source_evidence_verified` are explicitly false. No release or native pass.
The source evidence digest binds the contract but is not itself inspected.
Independent source review, real observation/closure and approved isolation
remain separate. No actual product, credential, path or release asset is in
this candidate. The synthetic test suite exercises this data contract only.

For an exact planned replacement/addition delta and a synthetic batch schedule, see
[Bounded batch plan checks](BOUNDED-BATCH.md). It does not verify actual copy or
marker consumption.
