[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'PAF package root directory.')]
    [string]$Dir,
    [Parameter(Mandatory = $true, HelpMessage = 'Launcher name (e.g. MyAppPortable).')]
    [string]$Name,
    [Parameter(Mandatory = $true, HelpMessage = '64-bit executable path relative to App\ (e.g. MyApp64\MyApp.exe).')]
    [string]$Exe64
)
$ErrorActionPreference = 'Stop'
$out = Join-Path $Dir "App\AppInfo\Launcher\$Name.ini"
if ($PSCmdlet.ShouldProcess($out, "Write PAL Launcher INI for $Name")) {
    New-Item -ItemType Directory -Path (Split-Path $out) -Force | Out-Null
    @"
[Launch]
ProgramExecutable64=$Exe64
DirectoryMoveOK=yes
SupportsUNC=yes

[Environment]
PORTABLE_DATA_DIR=%PAL:DataDir%\settings
"@ | Set-Content -Path $out -Encoding UTF8
    Write-Host "Wrote $out"
}
