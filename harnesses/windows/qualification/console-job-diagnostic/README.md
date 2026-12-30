# Fixed Windows console-flag / Job Object diagnostic

This is a non-media diagnostic for a fixed synthetic parent and descendant.
It compares `CREATE_NO_WINDOW` and `DETACHED_PROCESS` using separately
created anonymous jobs and the same compiled executable. It cannot launch
a chosen application, capture a screen or audio, show a window, accept a
target PID, access a user profile, or obtain elevated rights.

The reviewed test is intended for a disposable Windows x64 hosted runner.
It is not authorized for a user's active desktop. Do not change the entry
guard or substitute a real executable. The branch-scoped workflow compiles
the source with the in-box x64 C# compiler, creates a fresh isolated scratch
directory, and starts only the exact built diagnostic using an independent
60-second process timeout. The outer timeout is a refusal, not proof of
cleanup; the inner job's kill-on-close is best effort if its owner crashes.

Each case verifies a fresh job's kill-on-close/no-breakaway flags, exactly
one suspended apphost member before resume, the actual same executable
image path/disk hash/creation identity and native membership, explicit
parent/descendant readiness, and exact live native member list and active
count. Extra members are never counted as the two expected fixtures.
Only query-limited retained handles for members of that exact job are
opened. An extra is classified as a console helper only if its queried
image path equals the exact system conhost.exe path; its on-disk digest is
recorded. Unknown, unavailable or changing members refuse the diagnostic.
No raw PIDs, absolute paths, personal data or unknown image names/hashes
are printed. This assumes a trusted isolated scratch directory and does
not verify loaded image memory or Microsoft signing.

The detached case must have exactly two expected fixture members and
zero extras; it never waives a count failure. Both cases must terminate
only their owned job, prove exact parent and descendant termination codes,
all retained process handles signaled, and a native active/listed zero.
The no-window case may observe verified console helper extras **for
diagnosis only**; it never certifies a two-member containment gate.

Illustrative result (not an observed result):

```json
{
  "qualification": "hosted-fixed-job-diagnostic-only",
  "comparison": "console-helper-difference-observed",
  "valid": true,
  "native_client_qualified": false,
  "external_supervisor_qualified": false,
  "capture_qualified": false
}
```

`console-helper-difference-not-reproduced` is also an honest complete
diagnostic if both native cases meet their requirements without extras.
A failed or incomplete observation returns exit 2. An external timeout
cannot justify proceeding. No new process launches follow a failed
case. A Windows Server hosted result is not Windows 11 client or real
capture proof. This does not implement independent authenticated handle
custody, a second protective cover, fail-safe display privacy, audio
privacy, or release qualification; those require distinct reviewed
tests and real client-side evidence. No product code, capture, or
existing user state is involved.

## Observed hosted control

On the reviewed Windows Server 2025 runner, the actual fixed source run
[52704102525](https://github.com/SeanShaffer88/aitools/actions/runs/52704102525)
reported the following:

| Launch flag | Before resume | Active/listed after ready | Exact fixtures | Verified console helpers | Unknown | Final active/listed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CREATE_NO_WINDOW | 1 | 4 | 2 | 2 | 0 | 0 |
| DETACHED_PROCESS | 1 | 2 | 2 | 0 | 0 | 0 |

Both exact parent/descendant termination codes were `0x5151`; retained
handles signaled and both private jobs were empty. The two extra owned
members matched the system console-host path and identical on-disk
hash. Receipt artifact 18221810628, SHA-256
`776c56e07b32c65c9ec0018f7413e85ec96e9e4c163f7a85d17e42b1841a3e74`,
contains the actual compiler/source/executable identity and sanitized
result. This is one controlled Server observation, not a guarantee on
all Windows builds or a substitute for native client containment.

For your own reviewed disposable Windows Actions runner, use the
[fixed workflow](../../../../.github/workflows/test-fixed-console-job-diagnostic.yml)
as a recipe: compile the fixed source into a fresh ordinary temp directory
with the existing x64 compiler, hash the exact executable, invoke only
`--fixed-diagnostic` with the bounded external watchdog and verify the
receipt and return code. The repository's branch-scoped trigger is
deliberately not a generic automatic native test or reusable arbitrary
process launcher. Do not run from an ordinary user's desktop.
