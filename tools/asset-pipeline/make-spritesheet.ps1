[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory of frame images, sorted by name.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Frames per row in the output sheet.')]
    [int]$Columns = 8,
    [Parameter(HelpMessage = 'Size each frame is scaled to, e.g. 64 -> 64x64 cells.')]
    [int]$TileSize = 64,
    [Parameter(HelpMessage = 'Output image path, e.g. build/sheet.png.')]
    [string]$Output = 'spritesheet.png',
    [Parameter(HelpMessage = 'Label each cell with its source filename.')]
    [switch]$Label
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command magick -ErrorAction SilentlyContinue)) {
    throw 'ImageMagick (magick) was not found on PATH. Run tools/download-common-tools.ps1 first.'
}

$root = (Resolve-Path -Path $Path).Path
$frames = Get-ChildItem -Path $root -File -Include *.png, *.jpg, *.jpeg, *.webp | Sort-Object Name
if ($frames.Count -eq 0) { throw "No frame images found in $root" }

New-Item -ItemType Directory -Path (Split-Path -Parent $Output) -Force | Out-Null

$inputs = $frames | ForEach-Object { $_.FullName }
$montageArgs = @('montage') + $inputs + @('-tile', "${Columns}x", '-geometry', "${TileSize}x${TileSize}+2+2", '-background', 'none')
if ($Label) { $montageArgs += @('-label', '%f') }
$montageArgs += @($Output)

if ($PSCmdlet.ShouldProcess("$($frames.Count) frames", "montage -> $Output")) {
    & magick @montageArgs
    if ($LASTEXITCODE -ne 0) { throw "magick montage failed (exit $LASTEXITCODE)" }
    Write-Host "Wrote $Output from $($frames.Count) frames ($Columns columns, ${TileSize}px tiles)."
}
