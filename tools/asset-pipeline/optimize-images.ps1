[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory (searched recursively) containing images.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Overwrite originals. Default writes <name>.opt.<ext> alongside.')]
    [switch]$InPlace,
    [Parameter(HelpMessage = 'JPEG/WebP quality (default 82).')]
    [ValidateRange(1, 100)]
    [int]$Quality = 82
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
        $tmp = Join-Path $img.DirectoryName (".tmp-opt-$($img.Name)")
    } else {
        $tmp = Join-Path $img.DirectoryName ($img.BaseName + '.opt' + $img.Extension)
    }

    $ext = $img.Extension.ToLowerInvariant().TrimStart('.')
    switch ($ext) {
        'png'  { $args = @($img.FullName, '-strip', '-define', 'png:compression-level=9', '-define', 'png:compression-filter=5', '-define', 'png:compression-strategy=1', $tmp) }
        'jpg'  { $args = @($img.FullName, '-strip', '-quality', "$Quality", '-sampling-factor', '4:2:0', '-interlace', 'Plane', $tmp) }
        'jpeg' { $args = @($img.FullName, '-strip', '-quality', "$Quality", '-sampling-factor', '4:2:0', '-interlace', 'Plane', $tmp) }
        'webp' { $args = @($img.FullName, '-strip', '-quality', "$Quality", '-method', '6', $tmp) }
    }

    if ($PSCmdlet.ShouldProcess($img.FullName, "optimize -> $tmp")) {
        & magick @args
        if ($LASTEXITCODE -ne 0) { throw "magick failed for $($img.FullName) (exit $LASTEXITCODE)" }
        if (Test-Path $tmp) {
            $before = $img.Length
            $after = (Get-Item $tmp).Length
            $saved = [math]::Round(100.0 * ($before - $after) / $before, 1)
            if ($InPlace) {
                Move-Item $tmp $img.FullName -Force
            }
            Write-Host ("{0} -> {1:N0} bytes (saved {2}%)" -f $img.Name, $after, $saved)
        }
        if ($InPlace -and (Get-Command oxipng -ErrorAction SilentlyContinue)) {
            & oxipng -o 4 --strip safe --quiet $img.FullName
        }
    }
}
