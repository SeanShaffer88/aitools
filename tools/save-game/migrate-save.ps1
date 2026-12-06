[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Save file (JSON) to migrate.')]
    [string]$SaveFile,
    [Parameter(Mandatory = $true, HelpMessage = 'Schema JSON with defaults + target save_version.')]
    [string]$Schema,
    [Parameter(HelpMessage = 'New save_version to write. Default: schema save_version.')]
    [int]$NewVersion = 0
)

$ErrorActionPreference = 'Stop'

$savePath = (Resolve-Path -Path $SaveFile).Path
$schema = Get-Content -Path (Resolve-Path $Schema).Path -Raw | ConvertFrom-Json -AsHashtable
$save = Get-Content -Path $savePath -Raw | ConvertFrom-Json -AsHashtable

$target = if ($NewVersion -gt 0) { $NewVersion } else { [int]$schema['save_version'] }

$changed = $false
foreach ($key in $schema['required'].Keys) {
    if (-not $save.ContainsKey($key)) {
        $save[$key] = $schema['required'][$key]['default']
        $changed = $true
        Write-Host "added default for missing key: $key"
    }
}
if (-not $save.ContainsKey('save_version') -or [int]$save['save_version'] -ne $target) {
    $save['save_version'] = $target
    $changed = $true
    Write-Host "save_version -> $target"
}

if ($PSCmdlet.ShouldProcess($savePath, "migrate to save_version $target")) {
    if ($changed) {
        Copy-Item $savePath "$savePath.bak" -Force
        ($save | ConvertTo-Json -Depth 10) | Set-Content -Path $savePath -Encoding UTF8
        Write-Host "Migrated $savePath (backup: $savePath.bak)"
    } else {
        Write-Host "No changes needed: $savePath"
    }
}
