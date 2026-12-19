# TrayPad 1.0.1 — close-out note (2026-12-19)

> Superseded for startup: the exact v1.0.1 ZIP still crashes before opening. See [the 1.0.2 qualification](traypad-1.0.2-2026-12-19.md) for the tested 1.0.2 fix.

Fix release. The 1.0.0 exe did not open on the user's PC, and it
had no icon.

## What changed

- Link route: 1.0.0 was built on this VM with a forced route
  (rust-lld plus a hand-added crt2.o and
  --allow-multiple-definition) that mixed two C runtime starts.
  1.0.1 is built with the clean route: the gnullvm target's own
  linker, x86_64-w64-mingw32-clang from llvm-mingw, no RUSTFLAGS.
  Lesson: on this VM, do not force-link gnullvm. Use the target
  default linker with llvm-mingw in PATH.
- Icon: traypad.ico (drawn, multi-size) plus traypad.rc and a
  build.rs that embeds it with windres or rc.exe when one is
  found. On this VM the llvm-mingw windres shim is broken (it
  execs a missing /usr/bin/llvm-windres-18); the working shim is
  ~/workspace/tidytray-shims, which calls the standalone
  llvm-mingw tools tree. The exe now has a .rsrc section, and
  the app sets the class icon and WM_SETICON from resource 1.
- Release workflow: an existing release's assets are never
  overwritten now. The workflow publishes only when it creates
  the release itself.

## Gate

- cargo test: pass. cargo clippy with -D warnings: clean.
- Exe: PE32+ GUI x86-64, .rsrc section present, imports only
  system DLLs.
- Live run on the user's Windows PC is still the open check.
  1.0.0 failed that check; 1.0.1 awaits it.

## Release

- Repo: https://github.com/SeanShaffer88/TrayPad
- Release: https://github.com/SeanShaffer88/TrayPad/releases/tag/v1.0.1
- Zip: TrayPad-v1.0.1.zip
- SHA-256:
  1f9987dc05f5846b36c5598c2e3bc2e784b8ad571a97c44a036b31c612c8aba4
