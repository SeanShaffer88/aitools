[CmdletBinding()]
param(
    [Parameter(HelpMessage = 'Filter by name substring.')]
    [string]$Filter = '',
    [Parameter(HelpMessage = 'Also query the MSI registry uninstall keys (slower, more complete).')]
    [switch]$IncludeMsi
)

$ErrorActionPreference = 'Stop'

$rows = @()
$winget = winget list --disable-interactivity 2>$null
if ($winget) {
    $lines = $winget | Select-Object -Skip 1
    foreach ($line in $lines) {
        if ($line -match '^(?<name>.+?)\s{2,}(?<id>\S+)\s{2,}(?<ver>\S+)') {
            $rows += [pscustomobject]@{ Name = $Matches.name.Trim(); Id = $Matches.id; Version = $Matches.ver; Source = 'winget' }
        }
    }
}
if ($IncludeMsi) {
    $keys = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
    )
    foreach ($k in $keys) {
        Get-ItemProperty $k -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName } | ForEach-Object {
            $rows += [pscustomobject]@{ Name = $_.DisplayName; Id = $_.PSPath; Version = $_.DisplayVersion; Source = 'msi' }
        }
    }
}

if ($Filter) { $rows = $rows | Where-Object { $_.Name -match [regex]::Escape($Filter) } }
$rows | Sort-Object Name | Format-Table Name, Version, Source -AutoSize | Out-String | Write-Host
Write-Host "Total: $($rows.Count)"
