[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

chcp 65001 | Out-Null
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
Write-Host 'Console set to UTF-8 (code page 65001) for this session.'
Write-Host 'For persistence, set-console-utf8 via your $PROFILE or run with -OutputEncoding utf8 in CI.'
