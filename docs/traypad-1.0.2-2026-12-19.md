# TrayPad 1.0.2 Windows startup qualification

[TrayPad 1.0.2](https://github.com/SeanShaffer88/TrayPad/releases/tag/v1.0.2) fixes the startup crash observed in both 1.0.0 and 1.0.1. The Win32 font update triggered a synchronous callback while Rust still held a mutable state borrow. The patch releases that borrow before calling Windows; it does not move or migrate notes.

The [read-only stage](https://github.com/SeanShaffer88/TrayPad/actions/runs/50527508727) produced the exact Windows x64 ZIP. The qualification started the packaged app twice in a private Windows desktop with synthetic data, checked both window icons, typed Unicode text, observed autosave and exact reopen, and checked Ctrl+scroll in both directions with persistence and normal exit. The re-downloaded public ZIP matched the staged SHA-256 (`6e99feb60509449924d54fa2d8a044d9c995d908b7c3a5c10772176d45ddfd4e`). Earlier releases were not modified. No real notes, Windows 10 or ARM64 were tested.

**Reusable release lesson:** source tests and PE inspection do not prove Windows GUI startup. Run the exact package in an isolated profile with invented data before upload.
