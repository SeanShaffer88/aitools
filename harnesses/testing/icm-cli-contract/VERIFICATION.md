# Local synthetic harness verification

On Windows with Python 3.15, normal Python and optimized Python `-O` each ran 12 test cases: 11 passed, 0 failed, 1 skipped because symlink creation privilege was unavailable. The new default-retention test confirms a successful synthetic fixture remains available without any keep flag. No recursive cleanup occurs in the harness itself.

One independent, compatible, pre-reviewed local CLI implementation was tested with the exact authorized executable and a fresh synthetic fixture. Exit 0 and five positive checks: context pin, stale revision rejection, exact receipt, explicit wrong-digest refusal and unchanged fixture entries/file bytes. The successful fixture remained present by default. Executable pins, paths and raw local evidence stay private. This result proves only the documented synthetic CLI behavior, not an actual release or complete ICM conformance.

An intermediate earlier revision uncovered overflow error-label inconsistency in a mock process; the corrected checks pass. No safety check relies on Python assert. Simulator outputs only demonstrate the pure decision example; production resource status, real product execution and authorization are not tested. Mocked subprocess tests prove wrapper detection, not native process-tree behavior.

Remaining HOLD: actual OS process-tree containment, native symlink/reparse handling tests (one privilege-dependent test skipped), mapped-drive locality, hostile concurrent path races, external side effects, and final licensing/security review. No private project data, private binary, raw logs, credentials or personal identifiers are included here. No publication performed.
