[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$old = $env:PLAYWRIGHT_BROWSERS_PATH
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PSScriptRoot '.browsers'
Push-Location -LiteralPath $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw 'Set up the pinned Python packages and Chromium first. See README.md.'
    }
    & $python -I -m pytest -q -p no:cacheprovider --browser chromium test_browser.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
    $env:PLAYWRIGHT_BROWSERS_PATH = $old
}
