# Native Windows control accessibility check

Checks the names and roles exposed by both Windows UI Automation and MSAA for one explicitly selected, direct child HWND of a synthetic test application's main window. It never reads a control's Value/Text pattern, searches unrelated windows, sends input, or launches a selected target. Use only with an owned test application and synthetic non-sensitive labels. Accessible names may themselves contain private information; do not publish private output.

## Build and test (Windows 11, .NET Framework 4)

~~~powershell
$refs = 'UIAutomationClient','UIAutomationTypes','WindowsBase' | ForEach-Object {
    Get-ChildItem "$env:WINDIR\Microsoft.NET\assembly" -Recurse -Filter "$_.dll" |
        Select-Object -First 1 -ExpandProperty FullName
}
$out = Join-Path ([IO.Path]::GetTempPath()) 'NativeControlAccessibility.exe'
$source = (Resolve-Path .\NativeControlAccessibility.cs).Path
$argv = @('/nologo','/platform:x64',"/out:$out") + @($refs | ForEach-Object { "/r:$_" }) + @($source)
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" @argv
if ($LASTEXITCODE -eq 0) { & $out --self-test }
~~~

Self-test opens an owned WinForms test fixture, verifies an edit and button with known names, then deliberately supplies an incorrect name. Two PASS lines followed by an intentional FAIL and exit 0 are expected. It closes its own fixture. Run from an interactive Windows desktop, not a service session.

For a synthetic application known to have PID 1234 and a direct child control ID 100:

~~~powershell
& $out 1234 100 'Search label' Edit 'Search label' 42
~~~

Arguments: PID, dialog control ID, exact UIA name, UIA ControlType suffix, exact MSAA name, numerical MSAA role. Exit 0 exact match, 1 mismatch or inaccessible provider, 2 bad argument shape. Use a bounded external timeout for unresponsive providers. An exact UIA/MSAA match does not prove that a screen reader announces it, that keyboard navigation works, that it is visible or unclipped, or that a nested/non-HWND custom control is accessible. Test those separately. The self-test was verified with Windows 11 x64 and Framework 4 on December 22, 2026.
