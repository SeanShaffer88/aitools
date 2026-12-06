[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Asset directory to audit.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Flag images larger than this in either dimension.')]
    [int]$MaxDimension = 4096,
    [Parameter(HelpMessage = 'Flag audio files not in ogg/mp3/wav.')]
    [switch]$CheckAudioFormats,
    [Parameter(HelpMessage = 'Exit 1 when any issue is found (for CI).')]
    [switch]$Strict
)

$ErrorActionPreference = 'Stop'

$root = (Resolve-Path -Path $Path).Path
$issues = @()
$images = Get-ChildItem -Path $root -File -Include *.png, *.jpg, *.jpeg, *.webp -Recurse
$audios = Get-ChildItem -Path $root -File -Include *.wav, *.mp3, *.ogg, *.flac, *.m4a -Recurse
$videos = Get-ChildItem -Path $root -File -Include *.mp4, *.webm, *.mkv, *.mov -Recurse

foreach ($img in $images) {
    try {
        $info = & magick identify -format "%w %h" $img.FullName 2>$null
        $parts = $info -split ' '
        if ($parts.Count -ge 2 -and ([int]$parts[0] -gt $MaxDimension -or [int]$parts[1] -gt $MaxDimension)) {
            $issues += "OVERSIZED IMAGE: $($img.FullName) ($($parts[0])x$($parts[1]) > ${MaxDimension}px)"
        }
    } catch {
        $issues += "UNREADABLE IMAGE: $($img.FullName)"
    }
}

if ($CheckAudioFormats) {
    foreach ($a in $audios) {
        if ($a.Extension -notmatch 'wav|mp3|ogg') {
            $issues += "NON-STANDARD AUDIO (convert with normalize-audio): $($a.FullName)"
        }
    }
}

$totalMB = [math]::Round(((Get-ChildItem -Path $root -File -Recurse | Measure-Object -Property Length -Sum).Sum) / 1MB, 1)
Write-Host "Assets under $root"
Write-Host ("  images: {0}   audio: {1}   video: {2}   total: {3} MB" -f $images.Count, $audios.Count, $videos.Count, $totalMB)

if ($issues.Count -gt 0) {
    Write-Host "Issues ($($issues.Count)):" -ForegroundColor Yellow
    $issues | ForEach-Object { Write-Host "  $_" }
    if ($Strict) { exit 1 }
} else {
    Write-Host "No issues found."
}
