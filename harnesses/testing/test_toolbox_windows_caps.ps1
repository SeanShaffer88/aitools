#requires -Version 7.4
param([Parameter(Mandatory)][string]$Python)
$ErrorActionPreference='Stop'
$tool=Join-Path $PSScriptRoot '../../tools/testing/toolbox-windows-caps.ps1'
$root=Join-Path ([IO.Path]::GetTempPath()) ('toolbox-caps-'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root|Out-Null
try {
 $env:TOOLBOX_SYNTHETIC_SECRET='test'
 $job=@{Executable=$Python;ExecutableSha256=(Get-FileHash -LiteralPath $Python).Hash;WorkDirectory=$root;CpuPercent=30;WallSeconds=5;MemoryMiB=256;ProcessCount=4}
 function Trial($program,$extra=@(),$wall=5,$memory=256,$count=4) {
   $job.ArgumentVector=@('-I','-B','-c',$program)+$extra
   $job.WallSeconds=$wall; $job.MemoryMiB=$memory; $job.ProcessCount=$count
   $planned=& $tool @job | ConvertFrom-Json
   if($LASTEXITCODE -or $planned.status -ne 'planned'){throw 'Preview failed.'}
   & $tool @job -ApproveSha256 $planned.plan_sha256|ConvertFrom-Json
 }
 $job.ArgumentVector=@('-I','-B','-c',"open('unapproved','w').close()")
 $planned=& $tool @job | ConvertFrom-Json
 if($LASTEXITCODE -or (Test-Path "$root\unapproved")){throw 'Preview side effects.'}
 $denied=& $tool @job -ApproveSha256 ('0'*64)|ConvertFrom-Json
 if($LASTEXITCODE -ne 2 -or $denied.status -ne 'refused' -or (Test-Path "$root\unapproved")){throw 'Wrong approval was not refused.'}
 $good=Trial 'import os,sys;assert sys.argv[1:]==["","a b",chr(34),chr(92)];assert "TOOLBOX_SYNTHETIC_SECRET" not in os.environ;assert "PATH" not in os.environ' @('','a b','"','\')
 if($good.status -ne 'passed'){throw "Argument or environment proof failed: $($good|ConvertTo-Json -Compress)"}
 $timed=Trial 'import subprocess,sys,time,pathlib;child=subprocess.Popen([sys.executable,"-I","-c","import time;time.sleep(90)"]);pathlib.Path("pid.txt").write_text(str(child.pid));time.sleep(90)' -wall 2
 if($timed.status -ne 'timed_out' -or !(Test-Path "$root\pid.txt")){throw "Timeout or positive control failed: $($timed|ConvertTo-Json -Compress)"}
 $leaf=[int](Get-Content "$root\pid.txt")
 for($i=0;$i -lt 20 -and (Get-Process -Id $leaf -ErrorAction SilentlyContinue);$i++){Start-Sleep -Milliseconds 100}
 if(Get-Process -Id $leaf -ErrorAction SilentlyContinue){throw 'Descendant survived timeout.'}
 $mem=Trial 'exec("try:\n data=bytearray(192*1024*1024)\nexcept MemoryError:\n raise SystemExit(0)\nraise SystemExit(9)")' -memory 96
 if($mem.status -ne 'passed'){throw "Memory proof failed: $($mem|ConvertTo-Json -Compress)"}
 $count=Trial 'exec("import subprocess,sys,time\ntry:\n child=subprocess.Popen([sys.executable,chr(45)+chr(73),chr(45)+chr(99),chr(112)+chr(97)+chr(115)+chr(115)])\nexcept OSError:\n raise SystemExit(0)\ncode=child.wait(timeout=3)\nraise SystemExit(0 if code else 9)")' -count 1
 if($count.status -ne 'passed'){throw "Process limit proof failed: $($count|ConvertTo-Json -Compress)"}
 $failed=Trial 'raise SystemExit(7)'
 if($failed.status -ne 'failed' -or $failed.child_exit_code -ne 7){throw 'Child exit was lost.'}
 [ordered]@{preview='pass';wrong_approval='pass';argv='pass';environment='pass';wall_timeout_ms=$timed.elapsed_ms;descendant_cleanup='pass';memory_commit_cap='pass';active_process_cap='pass';cpu_configuration='accepted';child_error='pass'}|ConvertTo-Json -Compress
} finally {
 Remove-Item Env:\TOOLBOX_SYNTHETIC_SECRET -ErrorAction SilentlyContinue
 $target=(Resolve-Path -LiteralPath $root).Path
 $parent=(Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path.TrimEnd('\')+'\'
 if($target.StartsWith($parent,[StringComparison]::OrdinalIgnoreCase) -and [IO.Path]::GetFileName($target) -match '^toolbox-caps-[0-9a-f]{32}$') {
   Remove-Item -LiteralPath $target -Recurse -Force
 }
}
exit 0
