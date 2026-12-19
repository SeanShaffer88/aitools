# Close-out note: TrayPad 1.0.0 (2026-12-19)

## What shipped
- TrayPad 1.0.0: a standalone AMOLED notepad for Windows, built as
  the TrayVault pattern: pure Rust, no third-party crates, raw Win32.
- Repo: https://github.com/SeanShaffer88/TrayPad
- Release: https://github.com/SeanShaffer88/TrayPad/releases/tag/v1.0.0
  with TrayPad-v1.0.0.zip attached.
- It replaces the user's RNotepad fork (NotepadDark).

## Behavior
- One pure black window. No menus, no buttons, no status bar.
- Ctrl + scroll zooms the text size. The size is kept between runs.
- Text saves itself while typing (debounced) and on close, and comes
  back on the next run. No save prompt, ever.
- Files live in %APPDATA%\TrayPad\ (notes.txt, zoom.txt).
- Dark title bar and dark scrollbars match the black window.

## Proof
- Gate: cargo test passes (core store and zoom tests), clippy clean
  with -D warnings, release build produces a PE32+ GUI x86-64 exe
  (about 300 KB) that imports only system DLLs.
- Release zip SHA-256 shown on GitHub matches the local build:
  452eecbb439f1b39de1d27535d64c3dea75e7d316d6c95c7b810ee0b725b7f20
- Not yet run on the user's Windows PC. First run there is the live
  check.

## Notes
- Local Windows build route: x86_64-pc-windows-gnullvm with
  rust-lld and the llvm-mingw libs, plus the mingw crt2.o and
  --allow-multiple-definition. CI builds on windows-latest instead.
- The release workflow uploads its CI-built zip over the release
  asset when the tag run finishes, so the shipped zip stays the
  CI-verified one.
