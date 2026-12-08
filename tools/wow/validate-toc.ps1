[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Path to a .toc file or addon directory.')]
    [string]$Path,
    [Parameter(HelpMessage = 'Output JSON report.')]
    [switch]$Json,
    [Parameter(HelpMessage = 'Treat deprecated WoW API calls as errors.')]
    [switch]$StrictDeprecated
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$validator = Join-Path $repoRoot 'harnesses\wow\toc_validator.py'
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
$argsList = @($validator, $Path)
if ($Json) { $argsList += '--json' }
if ($StrictDeprecated) { $argsList += '--strict-deprecated' }
& $py @argsList
exit $LASTEXITCODE
