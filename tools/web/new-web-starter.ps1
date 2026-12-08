[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Starter: static-html-css-js, vite-ts-tailwind, express-ts-api, fastapi-python.')]
    [ValidateSet('static-html-css-js','vite-ts-tailwind','express-ts-api','fastapi-python')]
    [string]$Template,
    [Parameter(Mandatory = $true, HelpMessage = 'Destination directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Overwrite existing destination.')]
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$src = Join-Path $repoRoot "templates\web\$Template"
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force)" }
if ($PSCmdlet.ShouldProcess($Dir, "Scaffold web starter $Template")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Write-Host "Scaffolded web starter $Template at $Dir"
}
