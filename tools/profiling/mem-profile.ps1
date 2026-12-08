[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$FilePath,
    [string[]]$ArgumentList = @()
)
$ErrorActionPreference = 'Stop'
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$proc = Start-Process -FilePath $FilePath -ArgumentList $ArgumentList -NoNewWindow -PassThru
$peak = 0L
while (-not $proc.HasExited) {
    try {
        $proc.Refresh()
        if ($proc.PeakWorkingSet64 -gt $peak) { $peak = $proc.PeakWorkingSet64 }
    } catch {}
    Start-Sleep -Milliseconds 50
}
$sw.Stop()
[pscustomobject]@{
    ExitCode = $proc.ExitCode
    ElapsedMs = [math]::Round($sw.Elapsed.TotalMilliseconds, 2)
    PeakWorkingSetMB = [math]::Round($peak / 1MB, 2)
} | ConvertTo-Json
exit $proc.ExitCode
