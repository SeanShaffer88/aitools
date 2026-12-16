param(
 [Parameter(Mandatory)][string]$Launcher,
 [Parameter(Mandatory)][string]$Scratch,
 [switch]$Run
)
$ErrorActionPreference='Stop'
function Emit($status,$phase,$reason) {
 [ordered]@{schema=1;synthetic=$true;status=$status;phase=$phase;reason=$reason} | ConvertTo-Json -Compress
}
$phase='preflight'
try {
 if(!(Test-Path -LiteralPath $Launcher -PathType Leaf) -or ![IO.Path]::IsPathFullyQualified($Launcher) -or
    [IO.Path]::GetFileName($Launcher) -ine 'Toolbox.ps1' -or ![IO.Path]::IsPathFullyQualified($Scratch) -or
    (Test-Path -LiteralPath $Scratch)){throw 'Use a trusted absolute Toolbox.ps1 and a new absolute scratch folder.'}
 if(!$Run){Emit 'plan' $phase 'No files, model, or sandbox started. Add -Run to test the installed workflow.';exit 0}
 New-Item -ItemType Directory -Path $Scratch | Out-Null
 $Scratch=(Resolve-Path -LiteralPath $Scratch).Path
 $root=Join-Path $Scratch fixture
 New-Item -ItemType Directory -Path $root | Out-Null
 $source=Join-Path $root sample.py
 $original="def answer():`n    return 41`n`nprint(answer())`n"
 [IO.File]::WriteAllText($source,$original)
 $expected=Join-Path $Scratch expected.json
 [IO.File]::WriteAllText($expected,'"42\n"')
 git -C $root init -q -b synthetic
 if($LASTEXITCODE){throw 'Git initialization failed.'}
 git -C $root -c core.autocrlf=false add -- sample.py
 if($LASTEXITCODE){throw 'Git staging failed.'}
 git -C $root -c core.autocrlf=false -c user.name=Synthetic -c user.email=fixture@example.invalid -c core.hooksPath=NUL commit -qm fixture
 if($LASTEXITCODE){throw 'Synthetic commit failed.'}
 $hash=(Get-FileHash -LiteralPath $source).Hash
 $head=(git -C $root rev-parse HEAD)
 function Confirm-Source {
  if((Get-FileHash -LiteralPath $source).Hash -cne $hash -or (git -C $root rev-parse HEAD) -cne $head -or
     (git -C $root -c core.autocrlf=false status --porcelain)){throw 'Synthetic source or Git state changed.'}
 }
 $policy=Join-Path $Scratch allowed.json
 [IO.File]::WriteAllText($policy,(@{schema=1;root=$root;read=@('sample.py')}|ConvertTo-Json -Compress))
 $phase='draft'
 $draftArgs=@('--workspace',$root,'--policy',$policy,'--file','sample.py','--task',
       'Change only the numeric literal in the return statement from 41 to 42. Preserve every other line.')
 $plan=& $Launcher draft-review @draftArgs | ConvertFrom-Json
 if($LASTEXITCODE -or $plan.plan_sha256 -cnotmatch '^[a-f0-9]{64}$'){throw 'No usable draft plan.'}
 $draft=& $Launcher draft-review @draftArgs --run --approve-sha256 $plan.plan_sha256 | ConvertFrom-Json
 if($LASTEXITCODE -or $draft.status -ne 'review_only' -or $draft.model_attempted -ne $true -or $draft.patch_applied -ne $false){throw 'No verified local draft.'}
 Confirm-Source
 $patch=Join-Path $Scratch proposal.patch
 Copy-Item -LiteralPath $draft.patch -Destination $patch
 # Validate exact replacement text independently in a disposable duplicate index.
 $review=Join-Path $Scratch patch-review
 New-Item -ItemType Directory -Path $review | Out-Null
 [IO.File]::WriteAllText((Join-Path $review sample.py),$original)
 Push-Location -LiteralPath $review
 try {
  # This directory is not a checkout. Never run this command against the source.
  git apply --check -- $patch
  if($LASTEXITCODE){throw 'Patch does not fit the synthetic copy.'}
  git apply -- $patch
  if($LASTEXITCODE){throw 'Patch did not apply to the synthetic copy.'}
 } finally {Pop-Location}
 $replacement=$original.Replace('    return 41','    return 42')
 if([IO.File]::ReadAllText((Join-Path $review sample.py)) -cne $replacement -or
    @(Get-ChildItem -LiteralPath $review -Force).Count -ne 1){throw 'The patch changed more than the approved literal.'}
 $phase='sandbox'
 $name='synthetic-ai-'+[guid]::NewGuid().ToString('N').Substring(0,12)
 $sandboxArgs=@('--root',$root,'--patch',$patch,'--file','sample.py','--name',$name,'--expect-stdout',$expected)
 $plan=& $Launcher candidate-run @sandboxArgs|ConvertFrom-Json
 if($LASTEXITCODE -or $plan.plan_sha256 -cnotmatch '^[a-f0-9]{64}$'){throw 'No usable sandbox plan.'}
 $result=& $Launcher candidate-run @sandboxArgs --execute --approve-sha256 $plan.plan_sha256|ConvertFrom-Json
 if($LASTEXITCODE -or $result.status -ne 'passed'){throw 'Expected sandbox output was not verified.'}
 Confirm-Source
 Emit 'passed' $phase 'Only the numeric literal changed in the copy; output 42 verified; original Git state and bytes unchanged.'
 exit 0
} catch {
 Emit 'not_verified' $phase $_.Exception.Message
 exit 1
}
