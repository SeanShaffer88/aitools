# Bounded D3D11 synthetic workload (Windows 11 x64)

A small offscreen hardware-only D3D11 fixture and its owning-process watchdog
template for local GPU diagnostic validation. This is **not** a stress test,
benchmark, GPU capacity estimator, or product qualification. It does not
sample the desktop, enumerate processes, collect user files, or produce GPU
performance telemetry. The standalone receipt proves only whether the
exact synthetic workload finished under its supervisor.

Use this fixture only in an explicitly authorized, idle Windows test bench
with a hardware D3D11 device. Prefer an isolated qualification guest when
it exposes the required hardware; otherwise use a separately approved hardware
lab. Do not target an everyday host by default. Do not launch it as a routine background
check, during another native test, or on an occupied desktop. A guest may
not expose usable hardware; lack of a hardware device is unavailable
evidence, not permission to use WARP or increase workload.

## Bounds and prerequisites

- Windows 11 x64, already-installed x64 MSVC and Windows SDK with D3D11,
  DXGI and D3DCompiler; Python 3.11+ standard library. No installation,
  package downloads, elevation, driver changes or administrator rights.
- D3D feature level 11.0 hardware only; no WARP or software fallback.
- One RGBA8 1024×576 target (2.25 MiB) and one 2048×2048 reserve target
  (16 MiB), single mips/samples: **18.25 MiB explicit texture resources**.
  Driver allocations may exceed this; it is not an OS GPU memory limit.
- One reserve draw, at most four small full-screen draws per active frame,
  no more than 30 Hz and 360 frames; at most 12 seconds active submission.
  One in-flight completion query, maximum 80 ms bounded completion wait.
  No configurable workload escalation or automatic retry. Native driver
  calls themselves can stall; the supervisor limits the owned process.
- No visible window, swapchain, display capture, screen input, or audio.
  The fixture refuses a direct console/file stdout before hardware creation;
  the trusted owning supervisor provides a private pipe.
- The watchdog creates the process suspended, validates the reviewed SHA
  while holding a no-write/no-delete read handle, assigns the exact process
  to a private kill-on-close job, and only then resumes it. It admits only
  an ordinary local disk-volume path to the fixed executable name, rejects
  network/device aliases and reparse paths, passes only three explicitly
  inherited standard handles and a minimal Windows environment, and waits
  at most 30 seconds plus bounded cleanup. Job accounting must show zero
  active processes. No global process-list query or name-based termination.
  This is not a security sandbox for an arbitrary executable. Review and
  build the fixture in an isolated trusted directory and keep its loader
  dependencies trusted; file hash checks do not prove source provenance
  or defend against hostile concurrent changes to a trusted directory.

For generic reviewed-command wall/CPU/memory limits, use the existing
[Toolbox Windows caps helper](../../../tools/testing/toolbox-windows-caps.ps1).
This fixture supervisor specifically handles the fixed GPU workload and its
transient pipe protocol; do not generalize it into an arbitrary launcher.

## Review and build

From the repository root, select an existing **fresh local scratch
directory outside the checkout** and use the installed x64 MSVC developer
PowerShell. For example:

    $src = (Resolve-Path '.\harnesses\windows\d3d11-bounded-fixture\GpuD3D11Fixture.cpp').Path
    $tool = (Resolve-Path '.\harnesses\windows\d3d11-bounded-fixture\owned_fixture.py').Path
    # Set $scratch to an approved new local test directory; don't overwrite an old run.
    $fixture = Join-Path $scratch 'GpuD3D11Fixture.exe'
    cl /nologo /std:c++17 /EHsc /W4 /WX /O2 /MT $src "/Fo:$scratch\GpuD3D11Fixture.obj" "/Fe:$fixture" d3d11.lib dxgi.lib d3dcompiler.lib
    if ($LASTEXITCODE -ne 0) { throw 'Fixture build failed' }
    $sha = (Get-FileHash -LiteralPath $fixture -Algorithm SHA256).Hash
    $receipt = Join-Path $scratch 'fixture.json'
    python -I -B $tool --fixture $fixture --sha256 $sha --receipt $receipt

Default invocation is a **plan only**: validates local paths and exact
reviewed x64 executable digest, creates neither process nor receipt.
Review the plan and source/build identity. Only with separate explicit
scope for actual short GPU activity, pass the opt-in switch:

    python -I -B $tool --fixture $fixture --sha256 $sha --receipt $receipt --run-reviewed-fixture

The receipt path must be a new file under an existing local directory.
A successful actual run exits 0 with status pass, known good protocol,
hardware-ready handshake, positive completed frame count and zero job
descendants. Pass means the standalone bounded synthetic fixture completed,
not that Windows GPU counters or any monitoring application worked. Runtime
inconclusive/unavailable exits 1; unsupported platform or invalid local
scope/hash exits 2. A plan is not a native qualification pass.

## Privacy and integration boundary

The fixture emits its adapter identity only in an ephemeral READY pipe
handshake to a trusted owning supervisor. Never run it directly and save
its stdout, nor print or persist the handshake. This supervisor discards
raw output/diagnostics, retains only a fixed reason category, frame count,
exit/timeout/cleanup booleans and bounded stderr byte count. No paths,
hardware identifiers, PIDs, process names, screenshots or raw errors are
in the receipt. For product-specific counter tests, adapt the owning
supervisor only after independent review: match the exact fixture process
generation and adapter in memory; retain only anonymized fixture-specific
counts, known/partial coverage and comparison limitations. Keep suspended
launch/job ownership and strict receipt schema. Aggregate adapter activity
is not per-process GPU utilization. Missing baseline rows are not zero.
Never reduce the product's evidence requirements merely to force a pass.

## Tests and evidence limits

    python -I -B harnesses/windows/d3d11-bounded-fixture/test_owned_fixture.py

Synthetic tests use transcript strings, malformed input, pure outcome policy,
path/drive refusal, minimal PE architecture framing, fixed source-boundary
checks, and a Windows-only plan using an intentionally incomplete synthetic
PE header that is **never executed**. They do not invoke D3D, create a child
process, sample GPU counters, or prove the public supervisor's actual job
assignment/driver behavior. The public variant must be compiled and its
native run independently authorized and qualified on a suitable test bench
before relying on it for a real product. No captured host evidence belongs
in this repository.
