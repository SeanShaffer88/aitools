[CmdletBinding(SupportsShouldProcess = $true)]
param()
$ErrorActionPreference = 'Stop'
$iss = Join-Path $PSScriptRoot 'setup.iss'
if ($PSCmdlet.ShouldProcess($iss, 'Compile Windows 11 x64 Inno Setup installer')) {
    & ISCC.exe $iss
    if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }
}
