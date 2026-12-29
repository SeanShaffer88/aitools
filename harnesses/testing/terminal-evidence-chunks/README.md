# Synthetic terminal evidence chunks

Use this bounded helper when an authorized isolated test environment has no
approved file-return route, but can display its own **small synthetic receipt**.
It emits numbered Base64 lines, then verifies exact bytes against an
independently obtained SHA-256 on the receiving side. It never opens a
screenshot, controls a VM or launches an application. Base64 is not encryption.
Do **not** transmit personal files, actual captures, credentials, private
logs, or any bytes whose entire content is not already approved for transfer.

## Run the inert example

Requires Python 3.9+ (standard library only). The optional Windows sender
uses Windows PowerShell 5.1/7 without Python. Use existing, newly created
ordinary local folders outside a repository and away from real app data.
Use the canonical physical root spelling on Windows, not a DOS short name
or a path alias. The caller must verify isolation and explicitly allowlist
the root, exact
filename and expected SHA-256. Do not grant a generic directory-reading tool
to an untrusted agent.

For example, in two separate fresh synthetic folders, send the known bytes
`fixture only\n` (the displayed text is not the transport):

    python -c "from pathlib import Path; Path('sample.bin').open('xb').write(b'fixture only\n')"

From the sender's fresh folder, independently establish the source SHA-256
(for example, Get-FileHash -LiteralPath sample.bin on Windows or sha256sum
sample.bin on Linux). Verify the resulting digest through an independently
trusted evidence channel on the receiver; do not merely trust the hash
copied alongside the same transcript.

    python /path/to/terminal_chunks.py emit --root <absolute-sender-root> --name sample.bin --sha256 <expected-source-sha256> --synthetic

Or on Windows in the reviewed disposable console:

    .\Show-SyntheticEvidence.ps1 -Root <absolute-sender-root> -Name sample.bin -Sha256 <expected-source-sha256> -Synthetic

Copy **only** the complete displayed lines beginning EVIDENCE_FILE and ending
EVIDENCE_END into a new ordinary ASCII file named terminal.txt in the
receiver's fresh local folder. No shell prompts, headers, line wrapping or
manual reconstruction of missing bytes. Keep the original transcript.

    python /path/to/terminal_chunks.py recover --root <absolute-receiver-root> --transcript terminal.txt --name sample.bin --sha256 <independently-observed-sha256> --synthetic

The receiver will create only sample.bin with exclusive create, and refuse
if anything is already at that name. On failure retain the transcript and any
partial output for review; use a distinct new authorized folder only after
reconciling the failure. Emit reads once from a retained ordinary file handle;
the Windows sender holds FileShare.Read through hashing. The Python route
checks single-link regular file identity, length and write time before/after
the bounded read. The Windows sender rejects observed hardlink/reparse entries.
No recursive enumeration, network or arbitrary commands.

## Exact protocol and bounds

- One caller-allowlisted lowercase filename (letters/digits/dot/underscore/
  hyphen, 1–64 characters; no path separator, trailing dot or reserved DOS name).
- Original 1–8192 bytes; SHA-256 independent nonzero hex expected on both sides.
- Five unique ordered headers: filename, byte count, Base64 character count,
  three-digit chunk count and lowercase SHA-256.
- Sequential numbered C001/NNN:LL:<content> lines of exactly 64 characters,
  except last line, with exact index/count/declared length and canonical Base64.
- Exact matching filename footer and no extra/duplicate lines. ASCII only;
  consistent LF or CRLF accepted, final newline optional. Transcript <=18000 bytes.
- Receiver checks decoded byte length, canonical Base64 re-encoding and SHA-256
  before creating its output; verifies output bytes after close. Exit 0
  means exact scoped bytes emitted or recovered. Exit 2 means HOLD: malformed,
  unexpected, unsafe or I/O error. The PowerShell sender throws on refusal.

## Verification limits

Use these helpers only in an already verified, nonhostile, dedicated synthetic
scratch environment, with no concurrent modifications to the directories/files.
They inspect ordinary paths and reject linked entries; Windows drive type
guards refuse remote/mapped roots before probing. The Python POSIX path checks
do not detect all network mounts. On Windows, the PowerShell read handle denies
write/delete sharing; the Python retained read and identity checks are bounded
correlation, not an adversarial filesystem sandbox. Neither tool verifies a
screen capture, guest identity, process status, transport safety, independent
hash provenance, authenticity or the truth of a recovered receipt. Matching
bytes are not a passing native test, a release verdict or a power-loss guarantee.
Review separate process/guest/snapshot evidence and keep any failure intact.

## Test the helper

    python -I -B test_terminal_chunks.py

The suite uses only fresh generated synthetic files; no product, real logs,
network or guest. It tests round trips, bounds, independent pins, malformed
chunks, ordering, canonical padding, path escapes, overwrite refusal and
local identity guards. The Windows-only sender interoperability case invokes
the reviewed script with synthetic bytes using existing Windows PowerShell. The
test sets execution policy only for that exact child process; it does not
modify persistent policy or retry a policy refusal.
A missing Windows PowerShell or unavailable symlink capability is a reported
skip, not a supported-platform proof. Full native/release qualification is
outside this harness.
