[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory (searched recursively) of images to trim.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Overwrite originals. Default writes <name>.trimmed.<ext> alongside.')]
    [switch]$InPlace,
    [Parameter(HelpMessage = 'Border color to trim (default: auto-detect from corners). Use e.g. #00000000 for transparent.')]
    [string]$Fuzz = ''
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
        $tmp = Join-Path $img.DirectoryName (".tmp-trim-$($img.Name)")
    } else {
        $tmp = Join-Path $img.DirectoryName ($img.BaseName + '.trimmed' + $img.Extension)
    }
    $args = @($img.FullName, '-trim', '+repage')
    if ($Fuzz) { $args = @($img.FullName, '-fuzz', $Fuzz, '-trim', '+repage') }
    $args += @($tmp)
    if ($PSCmdlet.ShouldProcess($img.FullName, "trim borders -> $tmp")) {
        & magick @args
        if ($LASTEXITCODE -ne 0) { throw "magick failed for $($img.FullName) (exit $LASTEXITCODE)" }
        if ($InPlace) { Move-Item $tmp $img.FullName -Force }
        $before = $img.Length
        $after = (Get-Item $tmp).Length
        Write-Host ("{0}: {1:N0} -> {2:N0} bytes" -f $img.Name, $before, $after)
    }
}
