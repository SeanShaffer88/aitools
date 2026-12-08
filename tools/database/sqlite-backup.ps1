[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)][string]$Src,
    [Parameter(Mandatory = $true)][string]$Dst
)
$ErrorActionPreference = 'Stop'
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
if ($PSCmdlet.ShouldProcess($Dst, "Online SQLite backup from $Src")) {
    & $py -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $Src $Dst
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "OK   backed up $Src -> $Dst"
}
