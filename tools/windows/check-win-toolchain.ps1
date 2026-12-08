[CmdletBinding()]
param(
    [Parameter(HelpMessage = 'Output JSON summary.')]
    [switch]$Json
)

$ErrorActionPreference = 'Stop'
$tools = @('dotnet','rustc','cargo','go','cmake','cl','python','node','java','kotlinc','zig','pwsh')
$report = @()
foreach ($t in $tools) {
    $cmd = Get-Command $t -ErrorAction SilentlyContinue
    $report += [pscustomobject]@{ tool = $t; installed = [bool]$cmd; path = if ($cmd) { $cmd.Source } else { $null } }
}
if ($Json) { $report | ConvertTo-Json -Depth 3 } else { $report | Format-Table -AutoSize }
