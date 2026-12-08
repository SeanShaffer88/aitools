[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Addon folder and TOC name (e.g. CombatPulse).')]
    [string]$Name,
    [Parameter(Mandatory = $true, HelpMessage = 'Output directory for the scaffolded addon.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'Template variant: minimal, modular, frame-ui, slash-savedvars.')]
    [ValidateSet('minimal', 'modular', 'frame-ui', 'slash-savedvars')]
    [string]$Template = 'minimal',
    [Parameter(HelpMessage = 'Overwrite existing destination directory.')]
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$map = @{
    'minimal' = 'templates\wow\minimal-addon'
    'modular' = 'templates\wow\modular-addon'
    'frame-ui' = 'templates\wow\frame-ui-addon'
    'slash-savedvars' = 'templates\wow\slash-savedvars-addon'
}
$src = Join-Path $repoRoot $map[$Template]
if (-not (Test-Path $src)) { throw "Template not found: $src" }
if ((Test-Path $Dir) -and -not $Force) { throw "Destination exists: $Dir (use -Force to overwrite)" }

if ($PSCmdlet.ShouldProcess($Dir, "Scaffold WoW addon '$Name' from $Template")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    Copy-Item -Path (Join-Path $src '*') -Destination $Dir -Recurse -Force
    Get-ChildItem -Path $Dir -Filter '*.toc' | ForEach-Object {
        $newName = $_.Name -replace '^(MyAddon|ModularAddon|FrameDemo|SlashDBAddon)', $Name
        $content = (Get-Content $_.FullName -Raw) -replace '(MyAddon|ModularAddon|FrameDemo|SlashDBAddon)', $Name
        Set-Content -Path (Join-Path $Dir $newName) -Value $content -NoNewline
        if ($newName -ne $_.Name) { Remove-Item $_.FullName -Force }
    }
    Write-Host "Scaffolded WoW addon '$Name' at $Dir (template: $Template)"
}
