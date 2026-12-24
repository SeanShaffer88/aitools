# Native startup and reference-viewport policy (synthetic fixtures)

`window_binding.py` is a pure Python companion to the existing qualification
lab. It addresses a common native harness race: a startup splash can expose an
empty or transient window before the final UI is ready. Binding the first
handle can produce a false layout failure or an unsafe resize attempt.

No operating-system calls, process enumeration, window discovery, focus,
resize, screenshot, file operations, network or installer execution occur in
this module. It does not authenticate its inputs or certify a product. Callers
must acquire actual measurements through a separately reviewed native
controller in an approved isolated synthetic guest.

## Synthetic example and tests

From the repository root, on Windows or Linux using Python 3.10+:

```text
python -B harnesses/windows/qualification/example_window_binding.py
python -B harnesses/windows/qualification/test_window_binding.py
```

The example prints invented data and explicitly sets `native_tested: false`.
The tests exercise splash replacement, nonzero replacement, foreign owner even
if the displayed title matches, PID reuse, changed session/account/file/hash,
missing geometry, geometry changes, dwell and bounded sampling, strict
replacement after binding, wrong DPI, frame/work-area fit and measured client
and position. Both repository CI runners execute the test suite.

## Integrate the policy into a reviewed controller

1. Establish one exact, unique live process using a retained process identity,
   start time, session, owner, ordinary local executable file identity and
   pinned SHA-256. Map the evidence to `ProcessProof` using short opaque owner
   and file-identity tokens (not paths, titles or personal data). Re-prove these
   values for every sample. A process name or matching window title is not
   identity; missing or ambiguous proof must stop the operation before calling
   the policy. This model assumes the controller independently proves uniqueness.
2. Use `StartupBinder(expected, dpi)` with actual DPI expected at the test point.
   Feed `WindowSample` observations using monotonic elapsed time since the
   beginning of the startup observation. Zero handle has no owner/geometry;
   nonzero candidate handles require actual owner PID. The default 2-second
   dwell, three identical complete samples, maximum 1.5-second sample gap,
   90-second startup timeout and 256-sample cap are bounded and configurable.
   A same-process replacement, absent/incomplete/hidden window, unexpected
   DPI, changed geometry or excessive gap resets the startup dwell; a foreign
   owner or changed exact process proof refuses immediately. A terminal
   refusal means stop, not keep trying against new identities. The default
   limits are starting points, not universal application timing guarantees.
3. Before any candidate launch/resize, call `reference_fit` with the logical
   reference size, expected and measured DPI, physical monitor **work area**
   (excluding taskbar), total native frame dimensions and per-edge margin.
   `frame_width` and `frame_height` are outer minus client dimensions; a
   pre-launch frame estimate is admission only. With ordinary positive
   logical coordinates, physical pixels are rounded to nearest integer, ties
   upward. Reject unsupported DPI or an insufficient work area instead of
   forcing a custom resolution or silently reducing the reference viewport.
   Recalculate using the actual measured frame when the final window is bound.
   Record the untouched `BoundWindow.startup_geometry` and independently check
   initial client/outer placement against the actual monitor work area **before**
   any resize. Binding establishes stable identity and measurements, not a pass
   for startup placement; an off-screen startup is evidence even if a subsequent
   reference resize fits. Do not overwrite or conflate the two observations.
4. After `observe` returns a `BoundWindow`, never accept a replacement handle.
   `BoundWindow.check` requires the same retained identity, visible window,
   complete geometry and actual DPI; it does not permit rebinding. Re-prove
   these through the native controller immediately before any owned window
   operation. Run the same strict check after the operation and pass the
   actual measurement to `verify_reference`, which checks client size within
   at most one physical pixel and actual window placement in the measured
   work area, including margin. `BoundWindow.check` is stateless: it refuses
   timestamps before binding, but can accept a repeated timestamp at or after
   binding. The native controller must acquire a fresh sample for every action,
   enforce increasing observation time and retain its own operation/deadline
   guard. Alternatively continue using `StartupBinder.observe` for monotonic
   observations within its startup limits; those limits are not a full UI-test
   budget.
5. Keep acquisition, actual keyboard/focus/layout inspection and product
   lifecycle tests separate. Store native receipts privately and report the
   actual coverage and limitations, not a fabricated pass from the example.

## Verification limits

This is a policy unit-test model, not live Win32 identity validation. A caller
must reject unknown/foreign/ambiguous owners and retain the exact process and
final HWND; supplied synthetic token equality does not detect PID/HWND reuse
between observations, hostile races, handle-generation changes with the same
numeric value, monitor transitions, compositor overlays or all focus issues.
No title string is used as an authority. Actual monitor geometry, window
visibility, owner/session/start/file proof and UI behavior require native
measurement. A fit calculation proves only numerical feasibility, not visual
readability, keyboard navigation, native 200% coverage, or a completed resize.
The synthetic sample requirements and `BoundWindow` are deliberately not a
release receipt.
