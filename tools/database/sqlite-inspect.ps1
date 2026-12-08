[CmdletBinding()]
param([Parameter(Mandatory = $true)][string]$DbPath)
$ErrorActionPreference = 'Stop'
$py = if (Get-Command python3 -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
& $py -c "import json,sqlite3,sys; c=sqlite3.connect(sys.argv[1]); ts=[r[0] for r in c.execute(\"SELECT name FROM sqlite_master WHERE type='table'\")]; print(json.dumps({'db':sys.argv[1],'tables':{t:c.execute(f'SELECT COUNT(*) FROM \"{t}\"').fetchone()[0] for t in ts}},indent=2))" $DbPath
exit $LASTEXITCODE
