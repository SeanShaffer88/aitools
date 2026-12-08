[CmdletBinding()]
param([string]$Dir = '.')
$ErrorActionPreference = 'Stop'
$pat = 'AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----'
$hits = Get-ChildItem -Path $Dir -Recurse -File | Where-Object {
    $_.FullName -notmatch '\\\.git\\' -and $_.Name -notin @('find-secrets.ps1','find-secrets.sh')
} | Select-String -Pattern $pat -ErrorAction SilentlyContinue
if ($hits) { $hits; throw 'Potential secret detected!' }
Write-Host "OK   0 secret leaks found in $Dir"
