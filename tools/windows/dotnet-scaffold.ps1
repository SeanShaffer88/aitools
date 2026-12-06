[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'New project directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'dotnet template: console, wpf, winforms, classlib, web.')]
    [ValidateSet('console', 'wpf', 'winforms', 'classlib', 'web')]
    [string]$Template = 'console',
    [Parameter(HelpMessage = 'Project/namespace name. Default: directory name.')]
    [string]$Name = ''
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command dotnet -ErrorAction SilentlyContinue)) {
    throw 'dotnet not found. Install the .NET SDK (winget Microsoft.DotNet.SDK.8 — external-only package).'
}
if (-not $Name) { $Name = Split-Path -Leaf (Resolve-Path -Path $Dir -ErrorAction SilentlyContinue).Path }
if (-not $Name) { $Name = Split-Path -Leaf $Dir }

if ($PSCmdlet.ShouldProcess($Dir, "dotnet new $Template -n $Name")) {
    New-Item -ItemType Directory -Path $Dir -Force | Out-Null
    & dotnet new $Template -n $Name -o $Dir
    if ($LASTEXITCODE -ne 0) { throw "dotnet new failed (exit $LASTEXITCODE)" }
    & dotnet restore (Join-Path $Dir "$Name.csproj")
    Write-Host "Scaffolded $Template project '$Name' in $Dir"
}
