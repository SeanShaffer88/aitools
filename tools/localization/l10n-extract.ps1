[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Dir,
    [string]$Out = ''
)
$ErrorActionPreference = 'Stop'
$pat = '(?:\btr|\bt)\(\s*["'']([^"'']+)["'']\s*\)|\bL\[\s*["'']([^"'']+)["'']\s*\]'
$keys = [ordered]@{}
Get-ChildItem -Path $Dir -Recurse -File -Include *.gd,*.kt,*.cpp,*.lua,*.ts,*.js,*.py | ForEach-Object {
    $txt = Get-Content $_.FullName -Raw
    foreach ($m in [regex]::Matches($txt, $pat)) {
        $k = if ($m.Groups[1].Success) { $m.Groups[1].Value } else { $m.Groups[2].Value }
        if (-not $keys.Contains($k)) { $keys[$k] = $k }
    }
}
$json = $keys | ConvertTo-Json -Depth 4
if ($Out) { Set-Content -Path $Out -Value $json -Encoding UTF8 } else { Write-Output $json }
