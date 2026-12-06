[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$found = @()
$roots = @('C:\Program Files\Unity\Hub\Editor', 'C:\Program Files\Unity\Editor')
foreach ($r in $roots) {
    if (Test-Path $r) {
        Get-ChildItem -Path $r -Directory | ForEach-Object {
            $exe = Join-Path $_.FullName 'Editor\Unity.exe'
            if (Test-Path $exe) {
                $found += [pscustomobject]@{ Version = $_.Name; Path = $exe }
            }
        }
    }
}

if ($found.Count -eq 0) {
    Write-Host 'No Unity editors found in the default Hub locations. Use Unity Hub to install one.'
    exit 0
}
Write-Host 'Detected Unity editors:'
$found | Format-Table -AutoSize | Out-String | Write-Host
Write-Host 'Pass one to tools/unity/unity-build.ps1 via -EditorPath.'
