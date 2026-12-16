$ErrorActionPreference='Stop'
$test = Join-Path $PSScriptRoot test_toolbox_local_ai_workflow.ps1
$root = Join-Path ([IO.Path]::GetTempPath()) ('aitools-ai-plan-'+[guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($root)
$launcher = Join-Path $root Toolbox.ps1
$scratch = Join-Path $root new-scratch
[IO.File]::WriteAllText($launcher, 'throw "Do not run the launcher in a planning check"')
$pwsh = [Diagnostics.Process]::GetCurrentProcess().MainModule.FileName
$result = & $pwsh -NoProfile -File $test -Launcher $launcher -Scratch $scratch | ConvertFrom-Json
if($LASTEXITCODE -ne 0 -or $result.status -ne 'plan' -or !$result.synthetic -or (Test-Path -LiteralPath $scratch)){
    throw 'The synthetic plan ran the launcher or changed the work area'
}
[void][IO.Directory]::CreateDirectory($scratch)
$negative = & $pwsh -NoProfile -File $test -Launcher $launcher -Scratch $scratch | ConvertFrom-Json
if($LASTEXITCODE -eq 0 -or $negative.status -ne 'not_verified') { throw 'Existing scratch directory was accepted' }
'Local AI planning contract passed. No model or sandbox started.'
