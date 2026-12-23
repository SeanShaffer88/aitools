# SPDX-License-Identifier: MIT
# Requires a fresh, already running observer. Use separate fresh observers for Visible and Hidden controls.
param([Parameter(Mandatory)][string]$Scratch,[ValidateSet("Visible","Hidden")][Parameter(Mandatory)][string]$Mode)
$ErrorActionPreference='Stop'
# Guest-only admission mirrors WQLAB ordinary-user scope. Host-side isolation
# (NIC removal, shared folders, clipboard, drag/drop, USB) still needs review.
$os=Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$system=Get-ItemProperty -LiteralPath 'HKLM:\SYSTEM\CurrentControlSet\Control\SystemInformation'
$identity=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
if([int]$os.CurrentBuildNumber -lt 22000 -or $system.SystemProductName -cne 'VirtualBox' -or
   $env:PROCESSOR_ARCHITECTURE -cne 'AMD64' -or ![Environment]::UserInteractive -or
   $identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
 throw 'Offline interactive ordinary-user Windows 11 x64 VirtualBox only.'
}
$net=@([Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() | Where-Object {
 ($_.OperationalStatus -eq 'Up' -and $_.NetworkInterfaceType -ne 'Loopback') -or
 $_.NetworkInterfaceType -in @('Ethernet','Wireless80211')
})
if($net.Count){throw 'Remove network adapters and disconnect all non-loopback networking.'}
$dir=Get-Item -LiteralPath $Scratch
if(!$dir.PSIsContainer){throw 'Ordinary existing scratch directory required.'}
$ancestor=$dir
while($null -ne $ancestor){
 if($ancestor.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Reparse point in scratch ancestry.'}
 $ancestor=$ancestor.Parent
}
$dir=$dir.FullName
function Need($ok,$message){if(!$ok){throw $message}}
Need (Test-Path "$dir\ready.json") 'Observer must be ready first.'
Need (!(Test-Path "$dir\stop")) 'Observer already stopped.'
$visible=$null;$hidden=$null
try{
 if($Mode -eq "Visible"){
 $visible=Start-Process -FilePath "$env:SystemRoot\System32\cmd.exe" -ArgumentList '/d /c title SYNTHETIC-CONSOLE-VISIBILITY-CONTROL && timeout /t 8 /nobreak >nul' -WindowStyle Normal -PassThru
 Start-Sleep -Seconds 3
 Need ($visible.WaitForExit(12000)) 'Visible fixture timeout.'
 }
 if($Mode -eq "Hidden"){
 $psi=[Diagnostics.ProcessStartInfo]::new("$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe",'-NoProfile -NonInteractive -Command "Start-Sleep -Seconds 2"')
 $psi.UseShellExecute=$false
 $psi.CreateNoWindow=$true
 $hidden=[Diagnostics.Process]::Start($psi)
 Need ($hidden.WaitForExit(7000)) 'Hidden fixture timeout.'
 }
}finally{
 foreach($p in @($visible,$hidden)){if($p -and !$p.HasExited){$p.Kill();$p.WaitForExit()}}
 New-Item -ItemType File -Path "$dir\stop"|Out-Null
}
