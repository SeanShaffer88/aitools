[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory (searched recursively) containing audio files.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Output directory. Defaults to <Path>\normalized.')]
    [string]$OutDir,
    [Parameter(HelpMessage = 'Output format for every file.')]
    [ValidateSet('wav', 'mp3', 'ogg')]
    [string]$Format = 'ogg',
    [Parameter(HelpMessage = 'Target integrated loudness in LUFS (streaming default -16, podcasts -16, film -23).')]
    [double]$Loudness = -16,
    [Parameter(HelpMessage = 'Target true peak in dBTP.')]
    [double]$TruePeak = -1.5,
    [Parameter(HelpMessage = 'Single-pass mode (faster, less accurate). Default is two-pass EBU R128.')]
    [switch]$SinglePass
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    throw 'ffmpeg was not found on PATH. Run tools/download-common-tools.ps1 first.'
}

$root = (Resolve-Path -Path $Path).Path
$files = Get-ChildItem -Path $root -File -Include *.wav, *.mp3, *.ogg, *.flac, *.m4a -Recurse
if ($files.Count -eq 0) { Write-Warning "No audio files found under $root"; exit 0 }

$targetDir = if ($OutDir) { $OutDir } else { Join-Path $root 'normalized' }
New-Item -ItemType Directory -Path $targetDir -Force | Out-Null

foreach ($f in $files) {
    $rel = $f.FullName.Substring($root.Length).TrimStart('\', '/')
    $outPath = Join-Path $targetDir ([System.IO.Path]::ChangeExtension($rel, ".$Format"))
    New-Item -ItemType Directory -Path (Split-Path -Parent $outPath) -Force | Out-Null

    $lra = 11
    if ($PSCmdlet.ShouldProcess($f.FullName, "normalize to $Loudness LUFS -> $outPath")) {
        if ($SinglePass) {
            & ffmpeg -y -i $f.FullName -af "loudnorm=I=${Loudness}:TP=${TruePeak}:LRA=$lra" -ar 48000 $outPath
        } else {
            $pass1 = & ffmpeg -i $f.FullName -af "loudnorm=I=${Loudness}:TP=${TruePeak}:LRA=${lra}:print_format=json" -f null - 2>&1 | Out-String
            $get = { param($key) if ($pass1 -match "`"$key`":\s*`(-?[\d.]+)") { [double]$Matches[1] } else { $null } }
            $mi = & $get 'input_i'; $mtp = & $get 'input_tp'; $mlra = & $get 'input_lra'
            $mth = & $get 'input_thresh'; $off = & $get 'target_offset'
            if ($null -eq $mi) { throw "Could not parse loudnorm measurement for $($f.FullName)" }
            $af = "loudnorm=I=${Loudness}:TP=${TruePeak}:LRA=${lra}:measured_I=${mi}:measured_TP=${mtp}:measured_LRA=${mlra}:measured_thresh=${mth}:offset=${off}:linear=true:print_format=summary"
            & ffmpeg -y -i $f.FullName -af $af -ar 48000 $outPath
        }
        if ($LASTEXITCODE -ne 0) { throw "ffmpeg failed for $($f.FullName) (exit $LASTEXITCODE)" }
        Write-Host "$($f.Name) -> $outPath"
    }
}
