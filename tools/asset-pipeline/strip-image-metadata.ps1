[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory (searched recursively) containing images.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Overwrite the originals instead of writing <name>.stripped.<ext> files.')]
    [switch]$InPlace
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command magick -ErrorAction SilentlyContinue)) {
    throw 'ImageMagick (magick) was not found on PATH. Run tools/download-common-tools.ps1 first.'
}

$root = (Resolve-Path -Path $Path).Path
$images = Get-ChildItem -Path $root -File -Include *.png, *.jpg, *.jpeg, *.webp -Recurse
if ($images.Count -eq 0) { Write-Warning "No images found under $root"; exit 0 }

foreach ($img in $images) {
    if ($InPlace) {
        $tmp = Join-Path $img.DirectoryName (".tmp-strip-" + $img.Name)
    } else {
        $tmp = Join-Path $img.DirectoryName ($img.BaseName + '.stripped' + $img.Extension)
    }
    if ($PSCmdlet.ShouldProcess($img.FullName, "strip metadata -> $tmp")) {
        & magick $img.FullName -strip $tmp
        if ($LASTEXITCODE -ne 0) { throw "magick failed for $($img.FullName) (exit $LASTEXITCODE)" }
        if ($InPlace) {
            Move-Item $tmp $img.FullName -Force
        }
        Write-Host "stripped: $($img.Name)"
    }
}
