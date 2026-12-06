[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory (searched recursively) containing images.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Target width in px. 0 keeps the source width.')]
    [int]$Width = 0,
    [Parameter(HelpMessage = 'Target height in px. 0 keeps the source height.')]
    [int]$Height = 0,
    [Parameter(HelpMessage = 'Keep aspect ratio (fit inside Width x Height).')]
    [switch]$KeepAspect,
    [Parameter(HelpMessage = 'Output directory. Defaults to <Path>\resized. Directory structure is preserved.')]
    [string]$OutDir,
    [Parameter(HelpMessage = 'Convert all outputs to this format (png, jpg, webp). Empty keeps source format.')]
    [ValidateSet('', 'png', 'jpg', 'jpeg', 'webp')]
    [string]$Format = '',
    [Parameter(HelpMessage = 'JPEG/WebP quality 1-100.')]
    [ValidateRange(1, 100)]
    [int]$Quality = 90
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command magick -ErrorAction SilentlyContinue)) {
    throw 'ImageMagick (magick) was not found on PATH. Run tools/download-common-tools.ps1 first.'
}
if ($Width -le 0 -and $Height -le 0) {
    throw 'Specify -Width and/or -Height (use -KeepAspect to fit within the box).'
}

$root = (Resolve-Path -Path $Path).Path
$images = Get-ChildItem -Path $root -File -Include *.png, *.jpg, *.jpeg, *.webp -Recurse
if ($images.Count -eq 0) {
    Write-Warning "No images found under $root"
    exit 0
}

$targetDir = if ($OutDir) { $OutDir } else { Join-Path $root 'resized' }
New-Item -ItemType Directory -Path $targetDir -Force | Out-Null

foreach ($img in $images) {
    $rel = $img.FullName.Substring($root.Length).TrimStart('\', '/')
    $outPath = Join-Path $targetDir $rel
    if ($Format) { $outPath = [System.IO.Path]::ChangeExtension($outPath, ".$Format") }
    New-Item -ItemType Directory -Path (Split-Path -Parent $outPath) -Force | Out-Null

    if ($KeepAspect) {
        $geometry = "${Width}x${Height}>"
    } elseif ($Width -gt 0 -and $Height -gt 0) {
        $geometry = "${Width}x${Height}!"
    } elseif ($Width -gt 0) {
        $geometry = "${Width}x"
    } else {
        $geometry = "x${Height}"
    }

    $lossy = ($img.Extension -match 'jpg|jpeg') -or ($Format -match 'jpg|jpeg|webp')

    if ($PSCmdlet.ShouldProcess($img.FullName, "resize ${geometry} -> $outPath")) {
        $args = @($img.FullName, '-resize', $geometry, '-strip')
        if ($lossy) { $args += @('-quality', "$Quality") }
        $args += @($outPath)
        & magick @args
        if ($LASTEXITCODE -ne 0) { throw "magick failed for $($img.FullName) (exit $LASTEXITCODE)" }
        Write-Host "$($img.Name) -> $outPath"
    }
}
