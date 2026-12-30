# Fixed synthetic dual-custody diagnostic (disabled source)

A fixed, non-media Windows job/peer control for investigating exact
dual custody and refusal. It is not a generic process launcher. It runs
only its own benign fixed-role executable, creates anonymous owned jobs,
uses a one-use bounded native-authenticated local pipe, and duplicates
only the job query/terminate and child query/synchronize handles into
the specifically retained peer. No arbitrary PID, executable, capture,
audio, installer, desktop, or personal file inputs.

## Use and execution boundary

This review copy is **disabled**: `SourceOnly=true`. Its entry immediately
refuses execution (125). The [inert workflow proposal](hosted-workflow.yml.proposed)
contains invalid review pins and is not installed as a GitHub workflow.
Do not run it on a desktop, silently turn the marker off, or add its
execution to routine CI. For separately authorized disposable Windows
Server synthetic testing, independently review a new exact execution
source revision, six-file LF roster and fixed workflow-only trigger,
use only the existing pinned SDK, and record all receipts. Do not
substitute a product or arbitrary process. The exact earlier activated
test source differs from this review copy only in the source-only marker
and documentation; its complete six-file source roster was independently
checked before checkout/build. Its result is held by design.

The six build files are `DualCustody.csproj`, `OwnedCaptureJob.cs`,
`ProcessIdentity.cs`, `Program.cs`, `Protocol.cs`, and `global.json`.
Canonical roster serialization: those ordinal names, UTF-8, each line
`name<TAB>byte_length<TAB>lowercase_SHA256<LF>`, exact LF checkout
policy. The execution workflow must pin both the independently reviewed
source commit and the roster SHA, not merely its triggering commit.

## Verified synthetic example (hosted Windows Server only)

- Exact [activated source commit](https://github.com/SeanShaffer88/aitools/commit/c877051d902502ffff5104f5056ba2b880761ad2)
  and [separate reviewed workflow commit](https://github.com/SeanShaffer88/aitools/commit/ade3a9aa21327cc28634f98909b1765059140f0e).
- Six-file roster SHA-256:
  `2d7d1424f1fbbddfd98ca2b20bd5afef6c6b7717032cf2d0d5fcd258015afc78`.
- [Hosted run 52711766450](https://github.com/SeanShaffer88/aitools/actions/runs/52711766450)
  compiled exact source using SDK 10.0.405. Binary identity recorded in
  its sanitized receipt: DLL 91,648 bytes SHA-256
  `de0d21cf5670a12163341fd4395b2131b27b47019472244d927893d4cd83539e`;
  apphost 162,304 bytes SHA-256
  `c3f5985c57edf5327ccadafdddf1119f985cc34f53d2b73de50b6a01c60b9ea9`.
  The executable is not included or distributed in this review.
- [Sanitized evidence archive 18224192299](https://github.com/SeanShaffer88/aitools/actions/runs/52711766450/artifacts/18224192299),
  6,449 bytes, SHA-256 `ca190e0e8594290e4493c206e3acdca2fad7027063ab3efb155d9a43e027d48c`.
  Independently read back all 15 entries and verified the 13 individual
  case receipt hashes against the result. Identity receipt SHA-256
  `80b89000d2cf7346616f0ac99ac7e47f7cb0543c5883d04497ffba7ff1d84d72`; aggregate SHA-256 `1113942d60d35bbffbabbcb9735ec0166eda4822df219e113dcbae219c516bf7`.
  Artifacts may expire; these immutable hashes and observations preserve
  the identity of the reviewed evidence.

| Control | Verified hosted observation |
| --- | --- |
| Normal | Retained exact custody, one resume, both same-image owned job members live before explicit stop, both independently signaled, active/listed zero. |
| GuardLoss | Exact guard peer exit observed; pair remains live, supervisor retains exact custody and stops it; both signaled / zero. |
| WrongAck | Exact WrongNonce refused; direct job termination true, last error 0, exact retained child stop-code/signal, active/listed zero; guard typed no-start receipt. |
| MissingAck | Exact zero-byte ReadTimeout; same direct true/error 0, exact stop-code/signal, zero and guard no-start receipt. |
| Replay | Exact WrongKind refused; same direct true/error 0, exact stop-code/signal, zero and guard no-start receipt. |
| BadOffer | Exact creation mismatch independently established, PeerEof refusal; same direct true/error 0, exact stop-code/signal, zero and guard no-start receipt. |
| ForeignPeer | Exact different fixed pipe peer refused before candidate creation, duplication or resume; both benign peers exited. |
| SupervisorLoss | **Partial only:** guard observed exact supervisor exit and owned candidate cleanup, active/listed zero; driver does not independently retain exact guard exit. |

Seven fixed synthetic controls, one partial. All eight outer watches
reported actual supervisor signal and active/listed zero. All four
negative controls preserved no resume and typed independent guard
receipt as well as direct native true/error0 and exact exit0x5151 from
the retained child. The overall result is **not qualified**, exit 2,
and the hosted workflow conclusion is failed/held by design. Ordinary
repository CI is separate and is not this diagnostic.

An earlier separately pinned [observability run](https://github.com/SeanShaffer88/aitools/actions/runs/52710902817)
correctly refused WrongAck without resume, and guard-side cleanup was
observed, but the supervisor's combined helper returned false. That
failure was preserved; the individual failing API was not established.
The subsequent reviewed change directly stops only the reverified,
already owned suspended negative job, records the actual boolean/error,
and still requires exact signal/exit/zero and guard evidence. It does
not infer or waive a prior failure.

## Limits

The fixed runner is same-account isolated hosted Windows Server evidence,
not Windows 11 client, actual product containment, GUI or independent
backup-cover qualification, recording/capture or privacy proof. The
second same-image member is verified inside the owned job; no direct
kernel parent relationship is asserted. A peer precheck and a native
resume cannot be atomic with peer survival; immediate peer recheck
and sticky stop remain required. No simultaneous dual failure or
hostile same-account guarantee is established. The source-only default,
exact-count, exact-stop and overall hold must remain. Do not make a
product or release decision from these controls alone.

Related reviewed fixed synthetic tools: [console/job membership
diagnostic](../console-job-diagnostic/README.md) and
[split-launch identity control](../split-launch/README.md).
