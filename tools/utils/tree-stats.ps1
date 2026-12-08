[CmdletBinding()]
param([string]$Dir = '.')
$ErrorActionPreference = 'Stop'
$files = Get-ChildItem -Path $Dir -Recurse -File | Where-Object { $_.FullName -notmatch '\\\.git\\' }
$top = $files | Group-Object Extension | Sort-Object Count -Descending | Select-Object -First 12 Name, Count
[pscustomobject]@{ TotalFiles = $files.Count; TopExtensions = $top } | ConvertTo-Json -Depth 3
