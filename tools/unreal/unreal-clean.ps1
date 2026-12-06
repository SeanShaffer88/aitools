[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Unreal project directory (contains the .uproject).')]
    [string]$ProjectDir
)

$ErrorActionPreference = 'Stop'

$root = (Resolve-Path -Path $ProjectDir).Path
$dirs = @('Binaries', 'Intermediate', 'Saved', 'DerivedDataCache', 'Build')

foreach ($d in $dirs) {
    $full = Join-Path $root $d
    if (Test-Path $full) {
        if ($PSCmdlet.ShouldProcess($full, 'delete generated directory')) {
            Remove-Item $full -Recurse -Force
            Write-Host "Removed $full"
        }
    }
}
Write-Host 'Clean done. Regenerate project files with tools/unreal/unreal-generate-project.ps1.'
