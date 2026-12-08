[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory of built x64 artifacts.')]
    [string]$Dir,
    [Parameter(Mandatory = $true, HelpMessage = 'Output directory for zip + sha256.')]
    [string]$Out,
    [Parameter(Mandatory = $true, HelpMessage = 'Package base name.')]
    [string]$Name,
    [Parameter(HelpMessage = 'Semantic version.')]
    [string]$Version = '1.0.0'
)

$ErrorActionPreference = 'Stop'
$zip = Join-Path $Out "$Name-$Version-win11-x64.zip"
if ($PSCmdlet.ShouldProcess($zip, "Package Windows 11 x64 release")) {
    New-Item -ItemType Directory -Path $Out -Force | Out-Null
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Compress-Archive -Path (Join-Path $Dir '*') -DestinationPath $zip
    $hash = (Get-FileHash -Path $zip -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -Path "$zip.sha256" -Value "$hash  $(Split-Path -Leaf $zip)"
    Write-Host "Packaged $zip (sha256: $hash)"
}
