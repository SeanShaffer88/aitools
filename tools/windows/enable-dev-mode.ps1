[CmdletBinding(SupportsShouldProcess = $true)]
param()

$ErrorActionPreference = 'Stop'

$path = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock\AllowDevelopmentWithoutDevLicense'
$current = (Get-ItemProperty $path -ErrorAction SilentlyContinue).AllowDevelopmentWithoutDevLicense
if ($current -eq 1) {
    Write-Host 'Developer Mode is already enabled.'
    exit 0
}

if ($PSCmdlet.ShouldProcess('Developer Mode', 'enable (registry AllowDevelopmentWithoutDevLicense=1)')) {
    if (-not (Test-Path $path)) { New-Item $path -Force | Out-Null }
    Set-ItemProperty $path -Name AllowDevelopmentWithoutDevLicense -Value 1 -Type DWord
    Write-Host 'Developer Mode enabled. A sign-out/sign-in may be required for it to take effect.'
}
