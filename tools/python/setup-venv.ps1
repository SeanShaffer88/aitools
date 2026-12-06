[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(HelpMessage = 'Project directory containing requirements.txt (optional). Default: current directory.')]
    [string]$ProjectDir = '.',
    [Parameter(HelpMessage = 'Venv directory name. Default: .venv')]
    [string]$VenvName = '.venv',
    [Parameter(HelpMessage = 'Python launcher: python, py (Windows launcher), python3.')]
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command $Python -ErrorAction SilentlyContinue)) {
    throw "Python ('$Python') not found. Install it (tools/download-common-tools.ps1 installs Python.Python.3.12)."
}

$root = (Resolve-Path -Path $ProjectDir).Path
$venv = Join-Path $root $VenvName

if ($PSCmdlet.ShouldProcess($venv, 'python -m venv')) {
    if (-not (Test-Path $venv)) {
        & $Python -m venv $venv
        if ($LASTEXITCODE -ne 0) { throw "venv creation failed (exit $LASTEXITCODE)" }
        Write-Host "Created venv: $venv"
    } else {
        Write-Host "Venv already exists: $venv"
    }
    $pip = Join-Path $venv 'Scripts\pip.exe'
    $req = Join-Path $root 'requirements.txt'
    if (Test-Path $req) {
        & $pip install -r $req
        if ($LASTEXITCODE -ne 0) { throw "pip install failed (exit $LASTEXITCODE)" }
        Write-Host 'Installed requirements.txt'
    }
    Write-Host "Activate with: $venv\Scripts\Activate.ps1"
}
