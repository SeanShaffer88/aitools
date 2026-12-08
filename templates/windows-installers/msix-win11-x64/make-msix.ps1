[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Output MSIX path.')]
    [string]$OutMsix,
    [Parameter(HelpMessage = 'Optional PFX certificate path for SignTool (password read from env:SIGN_PFX_PASSWORD).')]
    [string]$CertPath = ''
)
$ErrorActionPreference = 'Stop'
if ($PSCmdlet.ShouldProcess($OutMsix, 'Pack Windows 11 x64 MSIX with MakeAppx')) {
    & makeappx.exe pack /f (Join-Path $PSScriptRoot 'mapping.txt') /p $OutMsix /o
    if ($LASTEXITCODE -ne 0) { throw "makeappx failed ($LASTEXITCODE)" }
    if ($CertPath) {
        if (-not $env:SIGN_PFX_PASSWORD) { throw 'Set SIGN_PFX_PASSWORD env var before signing.' }
        & signtool.exe sign /fd SHA256 /f $CertPath /p $env:SIGN_PFX_PASSWORD $OutMsix
        if ($LASTEXITCODE -ne 0) { throw "signtool failed ($LASTEXITCODE)" }
    }
    Write-Host "Built MSIX: $OutMsix"
}
