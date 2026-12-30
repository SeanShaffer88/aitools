# Private Windows registry-file fixture

Test actual Windows registry reads, writes, enumeration and persistence
without using an installed application's settings or a predefined registry
root. The fixture uses the documented RegLoadAppKeyW API and
REG_PROCESS_APPKEY. It creates one new file in an explicitly selected disposable
workspace and uses only its returned handle.

## Run

Use a disposable Windows x64 runner with Python 3.12 or newer. No administrator
rights, downloads, third-party Python packages or real registry keys are
needed. From the checked-out repository:

    python -I -B harnesses/windows/private-registry-hive/private_hive.py --parent . --run-synthetic

The parent must already exist and all its path components must be ordinary
directories. The program creates a fresh named directory and a previously
absent fixture.hiv. It will never load a supplied existing hive, mount it under
HKLM or HKCU, or fall back to another registry location. All data is synthetic.

Expected exit 0: JSON status passed, with eight groups of checks. It tests a
new empty hive, unnamed and named values, a child key, enumeration, deletion
and readback after all handles close and the file reopens read-only. It removes
only ordinary files with known fixture names directly inside that directory.
An unexpected entry or failed operation holds the fixture for inspection.
Exit 1 means failed or unavailable evidence. Do not retry with a real hive.

## Reuse and limits

Pass the returned handle to an adapter designed to receive an already-open
key. Keep application-specific validation and assertions in the application's
own test suite. This is not a sandbox for arbitrary programs: an adapter
which disregards the supplied handle could still access real registry keys.
Do not run unreviewed code or use this as proof of real-system registry,
service-control, privileged broker, recovery, uninstall or release behavior.

The original pattern was demonstrated by the Purgeon Windows source suite
using an independent fresh application-hive file. This standalone Python
implementation requires its own Windows execution evidence. The Windows
CI workflow runs this specific fixture only in a disposable runner.

Microsoft API reference:
https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regloadappkeyw

