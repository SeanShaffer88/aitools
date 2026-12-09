# DEPRECATED (2026-12-08): this tool uses the old PortableApps.com Format 3.8 rules. Do not use it for new packages. The one current rule set is Format 3.9, in SeanShaffer88/DevTools under portableapps/: tools/check-package.py is the shared preflight (--release mode), tools/build-paf.ps1 is the shared build, and tools/tools-manifest.json is the pinned-tool record. See portableapps/docs/24-paf-failure-root-cause-and-shared-tooling.md.
#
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
