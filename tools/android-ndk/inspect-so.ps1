[CmdletBinding()]
param(
    [Parameter(HelpMessage = 'Single .so file to inspect.')]
    [string]$SoFile,
    [Parameter(HelpMessage = 'Directory of .so files (searched recursively).')]
    [string]$Dir,
    [Parameter(HelpMessage = 'NDK root used to locate llvm-nm/llvm-objdump. Default: $env:ANDROID_NDK_ROOT')]
    [string]$NdkPath = $env:ANDROID_NDK_ROOT,
    [Parameter(HelpMessage = 'Only show JNI exports (Java_*/JNI_*).')]
    [switch]$JniOnly
)

$ErrorActionPreference = 'Stop'

if (-not $SoFile -and -not $Dir) { throw 'Pass -SoFile or -Dir.' }

$binDir = $null
if ($NdkPath) {
    $binDir = Get-ChildItem -Path (Join-Path $NdkPath 'toolchains\llvm\prebuilt') -Recurse -Directory -Filter bin -ErrorAction SilentlyContinue | Select-Object -First 1
}
$nm = if ($binDir) { Join-Path $binDir.FullName 'llvm-nm.exe' } else { 'llvm-nm' }
if (-not (Test-Path $nm)) { $nm = (Get-Command llvm-nm -ErrorAction SilentlyContinue).Source }
if (-not $nm) { throw 'llvm-nm not found in the NDK or on PATH.' }

$files = @()
if ($SoFile) { $files += (Resolve-Path $SoFile).Path }
if ($Dir) { $files += (Get-ChildItem -Path (Resolve-Path $Dir).Path -File -Include *.so -Recurse | ForEach-Object { $_.FullName }) }

foreach ($f in $files) {
    Write-Host "== $f"
    $syms = & $nm -D --defined-only $f 2>$null
    if ($LASTEXITCODE -ne 0) { Write-Warning "llvm-nm failed for $f"; continue }
    $lines = $syms | Where-Object { $_ -match '\sT\s' }
    $jni = $lines | Where-Object { $_ -match 'Java_|JNI_' }
    if ($JniOnly) {
        Write-Host "  JNI exports ($($jni.Count)):"
        $jni | ForEach-Object { Write-Host "    $_" }
    } else {
        Write-Host "  Exported text symbols: $($lines.Count)"
        Write-Host "  JNI exports: $($jni.Count)"
        if ($jni.Count -eq 0) { Write-Host '  (none — if this is a JNI plugin, check extern "C" and naming)' }
    }
}
