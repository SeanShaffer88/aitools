[CmdletBinding()]
param(
    [int]$Runs = 5,
    [int]$Warmup = 1,
    [double]$FailOverMs = 0,
    [switch]$Json,
    [Parameter(Mandatory = $true)][string[]]$Command
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
$argsList = @((Join-Path $repoRoot 'harnesses\profiling\bench_runner.py'), '--runs', $Runs, '--warmup', $Warmup)
if ($FailOverMs -gt 0) { $argsList += @('--fail-over-ms', $FailOverMs) }
if ($Json) { $argsList += '--json' }
$argsList += '--'
$argsList += $Command
& $py @argsList
exit $LASTEXITCODE
