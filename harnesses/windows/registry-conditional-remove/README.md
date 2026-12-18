# Windows registry conditional removal proof

This diagnostic checks whether a transacted read-then-delete preserves a registry value that another writer changes after the read. Use it to test a Windows installer design, not to remove real startup entries.

## Run

On Windows x64 with Rust:

```powershell
cargo run --locked --manifest-path harnesses/windows/registry-conditional-remove/Cargo.toml
```

The tool takes no path or value arguments. It uses a uniquely named scratch key under the current user's Software key and removes it before returning or reporting a test panic. It never opens Windows' Run key. Do not stop it mid-run; after forced interruption, a scratch key may remain.

## What it checks

The synthetic values test missing, changed, wrong-type, and exact matches; one unrelated value must remain. In the final case an ordinary handle writes a new value after a transacted handle has read the old value. The tool fails if the stale transaction commits and removes that new value.

Observed on one Windows 11 x64 host using winreg 0.52: the non-concurrent cases passed, but the interleaved write succeeded and the transaction removed it. The final command returned exit 1 and scratch-key readback found zero leftovers. This is a negative test of one ordering. A pass cannot prove safety for other interleavings, Windows builds, or registry views. Do not use this test as authorization to remove a preexisting value.

## Outcome in AppWrap

[AppWrap 1.15.2](https://github.com/SeanShaffer88/AppWrap/releases/tag/v1.15.2) preserves inherited sign-in entries and warns after applicable removals. The probe showed the tested transaction could erase a concurrent replacement. It is not an entry-cleanup tool and does not rule out every ownership check.

## AppWrap 1.15.3 qualification

[AppWrap 1.15.3](https://github.com/SeanShaffer88/AppWrap/releases/tag/v1.15.3) leaves inherited sign-in settings alone. It warns rather than deleting a value whose ownership it cannot prove. This scratch-key harness did not qualify an installer or its rollback. Use the release and [migration PR](https://github.com/SeanShaffer88/AppWrap/pull/127) for the separate Windows installer evidence.
