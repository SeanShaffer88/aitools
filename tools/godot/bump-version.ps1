[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'Godot project directory. Default: current directory.')]
    [string]$ProjectDir = '.',
    [Parameter(Mandatory = $true, HelpMessage = 'Preset name to update, e.g. Android.')]
    [string]$Preset,
    [Parameter(HelpMessage = 'Product version string, e.g. 1.2.0. Maps to version/name.')]
    [string]$VersionName = '',
    [Parameter(HelpMessage = 'Integer version code (Play Store requires increasing). Maps to version/code.')]
    [int]$VersionCode = 0
)

$ErrorActionPreference = 'Stop'

if (-not $VersionName -and $VersionCode -le 0) {
    throw 'Pass -VersionName and/or -VersionCode.'
}

$cfg = Join-Path (Resolve-Path -Path $ProjectDir).Path 'export_presets.cfg'
if (-not (Test-Path $cfg)) { throw "No export_presets.cfg in $ProjectDir" }

$text = Get-Content -Path $cfg -Raw
$blocks = [regex]::Matches($text, '\[preset\.\d+\].*?(?=\[preset\.\d+\]|\z)', 'Singleline')

$target = $null
foreach ($b in $blocks) {
    if ($b.Value -match '(?m)^name="' + [regex]::Escape($Preset) + '"') { $target = $b; break }
}
if (-not $target) { throw "Preset '$Preset' not found in $cfg" }

$block = $target.Value
if ($VersionName) { $block = [regex]::Replace($block, '(?m)^version/name=.*$', 'version/name="' + $VersionName + '"') }
if ($VersionCode -gt 0) { $block = [regex]::Replace($block, '(?m)^version/code=.*$', 'version/code=' + $VersionCode) }

if ($PSCmdlet.ShouldProcess($cfg, "bump preset '$Preset' (name='$VersionName', code=$VersionCode)")) {
    $newText = $text.Substring(0, $target.Index) + $block + $text.Substring($target.Index + $target.Length)
    Set-Content -Path $cfg -Value $newText -Encoding UTF8 -NoNewline
    Write-Host "Updated preset '$Preset' in $cfg"
}
