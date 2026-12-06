[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'Directory to open. Default: current directory.')]
    [string]$Dir = '.',
    [Parameter(HelpMessage = 'code executable. Default: code on PATH.')]
    [string]$Code = 'code'
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command $Code -ErrorAction SilentlyContinue)) {
    throw "VS Code ('$Code') not found. Install it (tools/download-common-tools.ps1 installs Microsoft.VisualStudioCode)."
}
$target = (Resolve-Path -Path $Dir).Path
if ($PSCmdlet.ShouldProcess($target, 'code .')) {
    & $Code $target
}
