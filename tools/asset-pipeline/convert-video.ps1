[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Video file or directory (searched recursively) to transcode.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Output directory. Defaults to <Path>\converted.')]
    [string]$OutDir,
    [Parameter(HelpMessage = 'Output container/codec: mp4 (H.264+AAC) or webm (VP9+Opus).')]
    [ValidateSet('mp4', 'webm')]
    [string]$Format = 'mp4',
    [Parameter(HelpMessage = 'CRF quality (lower = better/bigger; 18-28 typical).')]
    [ValidateRange(0, 51)]
    [int]$Crf = 23,
    [Parameter(HelpMessage = 'Audio bitrate, e.g. 128k.')]
    [string]$AudioBitrate = '128k',
    [Parameter(HelpMessage = 'Target width for downscaling (0 keeps source).')]
    [int]$Width = 0
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    throw 'ffmpeg was not found on PATH. Run tools/download-common-tools.ps1 first.'
}

$root = (Resolve-Path -Path $Path).Path
if (Test-Path $root -PathType Leaf) {
    $videos = @(Get-Item $root)
    $root = Split-Path -Parent $root
} else {
    $videos = Get-ChildItem -Path $root -File -Include *.mkv, *.mov, *.avi, *.mp4, *.webm, *.m4v -Recurse
}
if ($videos.Count -eq 0) { Write-Warning "No video files found at $Path"; exit 0 }

$targetDir = if ($OutDir) { $OutDir } else { Join-Path $root 'converted' }
New-Item -ItemType Directory -Path $targetDir -Force | Out-Null

foreach ($v in $videos) {
    $rel = if ($v.FullName.StartsWith($root)) { $v.FullName.Substring($root.Length).TrimStart('\', '/') } else { $v.Name }
    $outPath = Join-Path $targetDir ([System.IO.Path]::ChangeExtension($rel, ".$Format"))
    New-Item -ItemType Directory -Path (Split-Path -Parent $outPath) -Force | Out-Null

    $vf = @()
    if ($Width -gt 0) { $vf += "scale=${Width}:-2" }

    if ($Format -eq 'mp4') {
        $args = @('-y', '-i', $v.FullName)
        if ($vf.Count) { $args += @('-vf', ($vf -join ',')) }
        $args += @('-c:v', 'libx264', '-crf', "$Crf", '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', $AudioBitrate, '-movflags', '+faststart', $outPath)
    } else {
        $args = @('-y', '-i', $v.FullName)
        if ($vf.Count) { $args += @('-vf', ($vf -join ',')) }
        $args += @('-c:v', 'libvpx-vp9', '-crf', "$Crf", '-b:v', '0', '-row-mt', '1', '-c:a', 'libopus', '-b:a', $AudioBitrate, $outPath)
    }

    if ($PSCmdlet.ShouldProcess($v.FullName, "transcode -> $outPath")) {
        & ffmpeg @args
        if ($LASTEXITCODE -ne 0) { throw "ffmpeg failed for $($v.FullName) (exit $LASTEXITCODE)" }
        Write-Host "$($v.Name) -> $outPath"
    }
}
