[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'PAF package directory.')]
    [string]$Dir,
    [Parameter(Mandatory = $true, HelpMessage = 'Output zip path.')]
    [string]$Out
)
$ErrorActionPreference = 'Stop'
if ($PSCmdlet.ShouldProcess($Out, "Archive PAF directory $Dir")) {
    $parent = Split-Path -Parent $Out
    if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    if (Test-Path $Out) { Remove-Item $Out -Force }
    Compress-Archive -Path (Join-Path $Dir '*') -DestinationPath $Out
    $hash = (Get-FileHash -Path $Out -Algorithm SHA256).Hash.ToLowerInvariant()
    Set-Content -Path "$Out.sha256" -Value "$hash  $(Split-Path -Leaf $Out)"
    Write-Host "Packed $Out (sha256: $hash)"
}
