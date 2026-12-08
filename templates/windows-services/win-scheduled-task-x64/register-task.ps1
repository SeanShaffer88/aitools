[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$TaskName = 'AitoolsBackgroundX64'
)
$ErrorActionPreference = 'Stop'
$xmlPath = Join-Path $PSScriptRoot 'task.xml'
if ($PSCmdlet.ShouldProcess($TaskName, "Register Windows 11 x64 scheduled task from $xmlPath")) {
    Register-ScheduledTask -TaskName $TaskName -Xml (Get-Content $xmlPath -Raw) -Force
}
