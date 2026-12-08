[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Addon source directory.')]
    [string]$Dir,
    [Parameter(Mandatory = $true, HelpMessage = 'Output directory for packaged zip.')]
    [string]$Out,
    [Parameter(HelpMessage = 'Version string substituted for @project-version@.')]
    [string]$Version = '1.0.0'
)

$ErrorActionPreference = 'Stop'
$src = (Resolve-Path $Dir).Path
$addonName = Split-Path -Leaf $src
$zipPath = Join-Path $Out "$addonName-$Version.zip"

if ($PSCmdlet.ShouldProcess($zipPath, "Package WoW addon '$addonName' v$Version")) {
    New-Item -ItemType Directory -Path $Out -Force | Out-Null
    $staging = Join-Path ([System.IO.Path]::GetTempPath()) "wow-pkg-$addonName-$([Guid]::NewGuid().ToString('N'))"
    $dest = Join-Path $staging $addonName
    New-Item -ItemType Directory -Path $dest -Force | Out-Null
    try {
        Copy-Item -Path (Join-Path $src '*') -Destination $dest -Recurse -Force
        foreach ($drop in @('.git', '.github', 'tests', '.luacheckrc', '.luarc.json', '.pkgmeta')) {
            $p = Join-Path $dest $drop
            if (Test-Path $p) { Remove-Item $p -Recurse -Force }
        }
        Get-ChildItem -Path $dest -Filter '*.toc' | ForEach-Object {
            $c = (Get-Content $_.FullName -Raw) -replace '@project-version@', $Version
            Set-Content -Path $_.FullName -Value $c -NoNewline
        }
        if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
        Compress-Archive -Path $dest -DestinationPath $zipPath
        $hash = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
        Set-Content -Path "$zipPath.sha256" -Value "$hash  $(Split-Path -Leaf $zipPath)"
        Write-Host "Packaged $zipPath (sha256: $hash)"
    } finally {
        if (Test-Path $staging) { Remove-Item $staging -Recurse -Force }
    }
}
