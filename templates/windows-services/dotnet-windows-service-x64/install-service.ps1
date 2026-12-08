[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ServiceName = 'AitoolsWorkerX64',
    [Parameter(Mandatory = $true)][string]$ExePath
)
$ErrorActionPreference = 'Stop'
if ($PSCmdlet.ShouldProcess($ServiceName, "Create Windows 11 x64 service pointing to $ExePath")) {
    sc.exe create $ServiceName binPath= "`"$ExePath`"" start= auto
    if ($LASTEXITCODE -ne 0) { throw "sc.exe create failed ($LASTEXITCODE)" }
}
