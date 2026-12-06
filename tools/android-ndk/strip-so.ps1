[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Directory containing .so files (searched recursively).')]
    [string]$Dir,
    [Parameter(HelpMessage = 'NDK root used to locate llvm-strip. Default: $env:ANDROID_NDK_ROOT')]
    [string]$NdkPath = $env:ANDROID_NDK_ROOT,
    [Parameter(HelpMessage = 'Strip to a sibling <name>.stripped.so instead of overwriting.')]
    [switch]$KeepOriginal
)

$ErrorActionPreference = 'Stop'

if (-not $NdkPath) { throw 'NDK path unknown. Set ANDROID_NDK_ROOT or pass -NdkPath.' }
$llvmStrip = Get-ChildItem -Path (Join-Path $NdkPath 'toolchains\llvm\prebuilt') -Recurse -Filter 'llvm-strip.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $llvmStrip) { $llvmStrip = Get-Command llvm-strip -ErrorAction SilentlyContinue }
if (-not $llvmStrip) { throw 'llvm-strip not found in the NDK or on PATH.' }

$root = (Resolve-Path -Path $Dir).Path
$sos = Get-ChildItem -Path $root -File -Include *.so -Recurse
if ($sos.Count -eq 0) { Write-Warning "No .so files under $root"; exit 0 }

foreach ($so in $sos) {
    $target = if ($KeepOriginal) { Join-Path $so.DirectoryName ($so.BaseName + '.stripped.so') } else { $so.FullName }
    if ($PSCmdlet.ShouldProcess($so.FullName, "llvm-strip -> $target")) {
        $before = $so.Length
        & $llvmStrip.FullName --strip-unneeded $so.FullName
        if ($LASTEXITCODE -ne 0) { throw "llvm-strip failed for $($so.FullName) (exit $LASTEXITCODE)" }
        if ($KeepOriginal) {
            Copy-Item $so.FullName $target -Force
            & $llvmStrip.FullName --strip-unneeded $target
        }
        $after = (Get-Item $target).Length
        Write-Host ("{0}: {1:N0} -> {2:N0} bytes ({3}%)" -f $so.Name, $before, $after, [math]::Round(100.0 * ($before - $after) / $before, 1))
    }
}
