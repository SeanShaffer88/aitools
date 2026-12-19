# Native Win32 list startup check

This observer compares startup from process launch to **a visible native
list with the expected row count**. Use an isolated Windows 11 x64 interactive
session. Pass only trusted test builds, both configured for the same synthetic
data. Do not point it at software that changes the system on startup.

The [synthetic fixture](../fixtures/profiling/native-list-startup/ListFixture.cs)
opens a top-level window with a Win32 list and adds 250 invented rows after it
appears. The observer does not generate rows, install packages, write registry
keys, or terminate unresponsive processes. Build two copies of the fixture
with the installed .NET Framework compiler in the test session:

~~~powershell
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$fixture = Resolve-Path .\fixtures\profiling\native-list-startup\ListFixture.cs
& $compiler /nologo /platform:x64 /target:winexe /out:baseline.exe $fixture
& $compiler /nologo /platform:x64 /target:winexe /out:candidate.exe $fixture
powershell.exe -NoProfile -File .\harnesses\profiling\native-list-startup.ps1 -SelfTest
powershell.exe -NoProfile -File .\harnesses\profiling\native-list-startup.ps1 -Baseline .\baseline.exe -Candidate .\candidate.exe -Count 250
~~~

Build the candidate with `/define:SLOW` to exercise a deliberate 700 ms
loading delay. The default 500 ms gate should reject it.

The first observed launch of each build is reported separately
(not necessarily an OS cold start), then the script alternates launch order
and reports nearest-rank p50/p95 over the measured pairs. It requests a
normal close on only the process it started. If that fails, inspect the
disposable session; it does not force termination.

Pass means the row-count and time limits passed on that test machine, not
that every visible cell is correct or that keyboard focus, screen-reader
speech, responsiveness, idle memory, or installer safety passed. Loading
placeholders can reach the row count too early; do not use this signal for
such apps. Hosts, DPI, fixtures, cache state, and background activity affect
timings. A high-level test runner should still enforce a total timeout. The
self-test checks only the summary calculation; it does not launch an app.
