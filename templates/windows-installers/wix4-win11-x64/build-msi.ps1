[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'Output MSI file path.')]
    [string]$OutMsi = 'dist\SampleApp-win11-x64.msi'
)
$ErrorActionPreference = 'Stop'
if ($PSCmdlet.ShouldProcess($OutMsi, 'Build Windows 11 x64 MSI with WiX v4')) {
    & wix build -arch x64 (Join-Path $PSScriptRoot 'Package.wxs') -o $OutMsi
    if ($LASTEXITCODE -ne 0) { throw "wix build failed ($LASTEXITCODE)" }
    Write-Host "Built MSI: $OutMsi"
}
