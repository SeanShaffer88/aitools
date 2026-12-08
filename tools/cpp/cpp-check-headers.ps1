[CmdletBinding()]
param([string]$Dir = '.')
$ErrorActionPreference = 'Stop'
$files = Get-ChildItem -Path $Dir -Recurse -Include '*.h','*.hpp'
foreach ($f in $files) {
    $txt = Get-Content $f.FullName -Raw
    if ($txt -notmatch '#pragma once' -and $txt -notmatch '#ifndef\s+') {
        throw "Missing include guard: $($f.FullName)"
    }
}
Write-Host "OK   checked $($files.Count) C/C++ headers"
