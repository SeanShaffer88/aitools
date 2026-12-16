#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Executable,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ExecutableSha256,
    [Parameter(Mandatory)][string]$WorkDirectory,
    [string[]]$ArgumentVector=@(),
    [string]$ArgumentJson,
    [ValidateRange(1,1800)][int]$WallSeconds=60,
    [ValidateRange(64,8192)][int]$MemoryMiB=512,
    [ValidateRange(1,100)][int]$CpuPercent=25,
    [ValidateRange(1,32)][int]$ProcessCount=4,
    [ValidatePattern('^[0-9a-fA-F]{64}$')][string]$ApproveSha256
)
$ErrorActionPreference='Stop'
function LocalPath([string]$Path,[bool]$Directory) {
    if (![IO.Path]::IsPathFullyQualified($Path) -or $Path -notmatch '^[a-zA-Z]:\\' -or
        $Path.Substring(2).Contains(':') -or $Path -split '\\' -contains '..') {
        throw 'An absolute local path is required.'
    }
    $item=Get-Item -LiteralPath $Path
    if ($item.PSIsContainer -ne $Directory) { throw 'Wrong path type.' }
    $walk=$item
    while ($walk) {
        if ($walk.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Reparse paths are not supported.' }
        $walk=if ($walk.PSIsContainer) {$walk.Parent} else {$walk.Directory}
    }
    return $item.FullName
}
function Quote([string]$Value) {
    '"' + [regex]::Replace([regex]::Replace($Value,'(\\*)"','$1$1\"'),'(\\+)$','$1$1') + '"'
}
try {
    if (!$IsWindows -or ![Environment]::Is64BitProcess) { throw 'Requires Windows x64 PowerShell.' }
    $exe=LocalPath $Executable $false
    $cwd=LocalPath $WorkDirectory $true
    if ([IO.Path]::GetExtension($exe) -ne '.exe' -or
        [IO.Path]::GetFileNameWithoutExtension($exe) -in @('cmd','powershell','pwsh','bash','wsl','wscript','cscript')) {
        throw 'Use a trusted native executable, not a shell.'
    }
    if ($PSBoundParameters.ContainsKey("ArgumentJson")) {
        if ($PSBoundParameters.ContainsKey("ArgumentVector") -or $ArgumentJson.Length -gt 16384) {
            throw "Use only one argument input and keep JSON under 16384 characters."
        }
        $decoded = ConvertFrom-Json -InputObject $ArgumentJson -NoEnumerate
        if ($decoded -isnot [array] -or @($decoded | Where-Object { $_ -isnot [string] }).Count) {
            throw "Arguments must be a JSON string array."
        }
        $ArgumentVector = @($decoded)
    }
    if ($ArgumentVector.Count -gt 64) { throw 'Too many arguments.' }
    foreach ($a in $ArgumentVector) {
        if ($null -eq $a -or $a.Length -gt 2048 -or $a -match '[\x00-\x1f]') { throw 'Invalid argument.' }
    }
    if ((Get-Item -LiteralPath $exe).Length -gt 512MB) { throw 'Executable exceeds the pin verification limit.' }
    $pin=$ExecutableSha256.ToLowerInvariant()
    if ((Get-FileHash -LiteralPath $exe).Hash -ne $pin) { throw 'Executable hash does not match.' }
    $command=(@(Quote $exe)+@($ArgumentVector | ForEach-Object { Quote $_ })) -join ' '
    if ($command.Length -gt 16000) { throw 'Command is too long.' }
    $limits=[ordered]@{wall_seconds=$WallSeconds;memory_mib=$MemoryMiB;cpu_percent=$CpuPercent;process_count=$ProcessCount}
    $review=[ordered]@{schema=1;executable=$exe;executable_sha256=$pin;cwd=$cwd;argv=$ArgumentVector;limits=$limits;helper=(Get-FileHash -LiteralPath "$PSScriptRoot\toolbox-windows-caps.cs").Hash;launcher=(Get-FileHash -LiteralPath $PSCommandPath).Hash}
    $hash=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes(($review | ConvertTo-Json -Depth 8 -Compress)))).ToLowerInvariant()
    if (!$ApproveSha256) {
        [ordered]@{schema=1;status='planned';plan_sha256=$hash;limits=$limits} | ConvertTo-Json -Compress
        exit 0
    }
    if ($ApproveSha256 -ne $hash) { throw 'Approval does not match the plan.' }
    Add-Type -LiteralPath "$PSScriptRoot\toolbox-windows-caps.cs"
    $r=[ToolboxWindowsCaps]::Execute($exe,$command,$cwd,$pin,$WallSeconds,$MemoryMiB,$CpuPercent,$ProcessCount)
    [ordered]@{schema=1;status=$r.status;plan_sha256=$hash;limits=$limits;elapsed_ms=$r.elapsed_ms;child_exit_code=$r.child_exit_code} | ConvertTo-Json -Compress
    if ($r.status -eq 'passed') { exit 0 }
    if ($r.status -eq 'timed_out') { exit 124 }
    exit 1
} catch {
    [ordered]@{schema=1;status='refused';error=$_.Exception.GetBaseException().Message} | ConvertTo-Json -Compress
    exit 2
}
