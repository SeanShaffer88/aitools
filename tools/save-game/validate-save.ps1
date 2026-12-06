[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Save file (JSON) to validate.')]
    [string]$SaveFile,
    [Parameter(Mandatory = $true, HelpMessage = 'Schema JSON with required keys + save_version (see templates/save/save-schema.example.json).')]
    [string]$Schema,
    [Parameter(HelpMessage = 'Exit 1 on any issue (for CI).')]
    [switch]$Strict
)

$ErrorActionPreference = 'Stop'

$save = Get-Content -Path (Resolve-Path $SaveFile).Path -Raw | ConvertFrom-Json -AsHashtable
$schema = Get-Content -Path (Resolve-Path $Schema).Path -Raw | ConvertFrom-Json -AsHashtable

$issues = @()
$expectedVersion = [int]$schema['save_version']
if ($save.ContainsKey('save_version')) {
    if ([int]$save['save_version'] -ne $expectedVersion) {
        $issues += "save_version mismatch: save has $($save['save_version']), schema expects $expectedVersion (migrate first)"
    }
} else {
    $issues += 'missing key: save_version'
}

foreach ($key in $schema['required'].Keys) {
    if (-not $save.ContainsKey($key)) { $issues += "missing key: $key" }
}
foreach ($key in $save.Keys) {
    if (-not $schema['required'].ContainsKey($key)) { $issues += "unknown key (forward-compat): $key" }
}

if ($issues.Count -gt 0) {
    Write-Host "INVALID: $SaveFile" -ForegroundColor Yellow
    $issues | ForEach-Object { Write-Host "  $_" }
    if ($Strict) { exit 1 }
} else {
    Write-Host "VALID: $SaveFile (save_version $($save['save_version']))"
}
