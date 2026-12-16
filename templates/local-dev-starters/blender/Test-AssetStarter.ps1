[CmdletBinding()]
param([string]$Python = (Join-Path $PSScriptRoot '.venv311\Scripts\python.exe'))
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$dir = Join-Path $PSScriptRoot ('proof-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
$asset = Join-Path $dir 'prop.glb'
$script = Join-Path $PSScriptRoot 'asset_starter.py'
& $Python -I $script create $asset
if ($LASTEXITCODE -ne 0) { throw 'GLB creation failed.' }
& $Python -I $script verify $asset
if ($LASTEXITCODE -ne 0) { throw 'GLB verification failed.' }
$hash = (Get-FileHash -LiteralPath $asset).Hash
& $Python -I $script create $asset
if ($LASTEXITCODE -eq 0 -or (Get-FileHash -LiteralPath $asset).Hash -ne $hash) {
    throw 'The script did not refuse an occupied output.'
}
[ordered]@{ passed = $true; glb_sha256 = $hash } | ConvertTo-Json -Compress
