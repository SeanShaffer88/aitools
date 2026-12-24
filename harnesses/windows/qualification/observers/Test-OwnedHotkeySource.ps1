# SPDX-License-Identifier: MIT
# Parse and compile declarations only. Never invoke the watcher or native APIs.
param([string]$Source=$PSScriptRoot)
$ErrorActionPreference='Stop'
$file=Join-Path $Source 'Watch-OwnedHotkey.ps1'
$tokens=$null;$errors=$null
$null=[Management.Automation.Language.Parser]::ParseFile($file,[ref]$tokens,[ref]$errors)
if($errors.Count){throw "Owned chord parser reported: $errors"}
$body=[IO.File]::ReadAllText($file)
foreach($required in @('ConfirmSyntheticGuest','VirtualBox','UserInteractive','AMD64','WindowsBuiltInRole','NetworkInterface',
 'OpenSubKey(''Control Panel\Keyboard'',$false)','ExpectedPrintScreenSetting','ValidateRange(3,30)',
 'RegisterHotKey(own.Handle,Id,mods|MOD_NOREPEAT,vk)','PeekMessage(out packet,own.Handle,WM_HOTKEY,WM_HOTKEY,PM_REMOVE)',
 'UnregisterHotKey(own.Handle,Id)','Marshal.GetLastWin32Error()','own.DestroyHandle()')){
 if(!$body.Contains($required)){throw "Missing fixed scope or cleanup marker: $required"}
}
# Source regression guard, not a proof against malicious code.
if($body -match 'SetWindowsHookEx|GetAsyncKeyState|GetKeyboardState|GetKeyState|GetRawInput|RegisterRawInputDevices|SendInput|keybd_event|PostMessage|SendMessage|EnumWindows|GetWindowText|Get-Clipboard|CopyFromScreen|Set-ItemProperty|New-ItemProperty|Remove-ItemProperty|SetValue\(|DeleteValue\(|CreateSubKey\('){throw 'Unexpected monitoring, input synthesis, capture or registry mutation API'}
$m=[regex]::Match($body,'(?s) -TypeDefinition @"\r?\n(.*?)\r?\n"@')
if(!$m.Success){throw 'Missing embedded C# declarations'}
$csharp=$m.Groups[1].Value
$imports=@([regex]::Matches($csharp,'extern bool (\w+)\(')|ForEach-Object{$_.Groups[1].Value})
if(($imports -join ',') -ne 'RegisterHotKey,UnregisterHotKey,PeekMessage' -or ([regex]::Matches($csharp,'DllImport\(')).Count -ne 3){throw 'Unexpected native API surface'}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -ReferencedAssemblies System.Windows.Forms -TypeDefinition $csharp
function Assert-Receipt([string]$Chord,[uint32]$Tuple,[bool]$Expected){
 if([OwnedHotkeyObserver]::Matches($Chord,$Tuple) -ne $Expected){throw "Pure tuple check failed: $Chord"}
}
# These are invented fixed protocol tuples, not captured input or test logs.
Assert-Receipt PrintScreen 0x002C0000 $true
Assert-Receipt PrintScreen 0x002C4000 $true
Assert-Receipt PrintScreen 0x002C0004 $false
Assert-Receipt PrintScreen 0x00780006 $false
Assert-Receipt CtrlShiftF9 0x00780006 $true
Assert-Receipt CtrlShiftF9 0x00784006 $true
Assert-Receipt CtrlShiftF9 0x00780002 $false
Assert-Receipt CtrlShiftF9 0x002C0000 $false
Assert-Receipt Unknown 0x002C0000 $false
Write-Output 'OWNED_HOTKEY_SOURCE_ONLY PASS parser, admission/privacy/native API markers, C# compile, 9 invented pure tuple cases; no registration or input attempted.'
