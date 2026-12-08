[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Kit: sqlite-python, sqlite-cpp, sqlite-rust, sqlite-kotlin-android.')]
    [ValidateSet('sqlite-python','sqlite-cpp','sqlite-rust','sqlite-kotlin-android')]
    [string]$Kit,
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir,
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot "templates\database\$Kit"
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, "Scaffold SQLite kit $Kit")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Scaffolded SQLite kit $Kit at $Dir"
}
