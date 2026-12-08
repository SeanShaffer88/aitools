[CmdletBinding(SupportsShouldProcess = $true)]
param()
$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'installer.nsi'
if ($PSCmdlet.ShouldProcess($script, 'Compile Windows 11 x64 NSIS installer')) {
    & makensis.exe $script
    if ($LASTEXITCODE -ne 0) { throw "makensis failed ($LASTEXITCODE)" }
}
