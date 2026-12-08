[CmdletBinding()]
param([string]$Dir = '.')
$ErrorActionPreference = 'Stop'
$files = Get-ChildItem -Path $Dir -Recurse -Filter '*.kt'
foreach ($f in $files) {
    $txt = Get-Content $f.FullName -Raw
    if ($txt -notmatch 'package\s+') { throw "Missing package declaration: $($f.FullName)" }
}
Write-Host "OK   checked $($files.Count) Kotlin files"
