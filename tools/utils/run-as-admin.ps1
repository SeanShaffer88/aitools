[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Script to re-run elevated, e.g. .\tools\download-common-tools.ps1')]
    [string]$Script,
    [Parameter(HelpMessage = 'Arguments to forward to the script.')]
    [string]$Arguments = ''
)

$ErrorActionPreference = 'Stop'

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host 'Already running as Administrator.'
    exit 0
}

$full = (Resolve-Path -Path $Script).Path
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = 'powershell.exe'
$psi.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$full`" $Arguments"
$psi.Verb = 'runas'
$psi.UseShellExecute = $true

try {
    [System.Diagnostics.Process]::Start($psi) | Out-Null
    Write-Host "Relaunched elevated: $full $Arguments"
    exit 0
} catch {
    throw "Failed to elevate (user cancelled the UAC prompt?): $($_.Exception.Message)"
}
