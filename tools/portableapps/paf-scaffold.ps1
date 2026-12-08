[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Portable app name (e.g. MyAppPortable).')]
    [string]$Name,
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Overwrite existing destination.')]
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot 'templates\portableapps\full-paf-skeleton'
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, "Scaffold PortableApps.com package '$Name'")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    $ai = Join-Path $Dir 'App\AppInfo\appinfo.ini'
    (Get-Content $ai -Raw) -replace 'MyApp', $Name | Set-Content $ai -NoNewline
    Write-Host "Scaffolded PAF package '$Name' at $Dir"
}
