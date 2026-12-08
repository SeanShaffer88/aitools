[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true, HelpMessage = 'Source addon directory.')]
    [string]$Dir,
    [Parameter(HelpMessage = 'WoW flavor folder: _retail_, _classic_, _classic_era_, _ptr_.')]
    [ValidateSet('_retail_', '_classic_', '_classic_era_', '_ptr_')]
    [string]$Flavor = '_retail_',
    [Parameter(HelpMessage = 'WoW root directory (default C:\Program Files (x86)\World of Warcraft).')]
    [string]$WowRoot = 'C:\Program Files (x86)\World of Warcraft',
    [Parameter(HelpMessage = 'Create a directory junction instead of copying files.')]
    [switch]$Junction
)

$ErrorActionPreference = 'Stop'
$src = (Resolve-Path $Dir).Path
$addonName = Split-Path -Leaf $src
$addonsDir = Join-Path $WowRoot "$Flavor\Interface\AddOns"
$target = Join-Path $addonsDir $addonName

if ($PSCmdlet.ShouldProcess($target, "Deploy WoW addon '$addonName' ($Flavor)")) {
    New-Item -ItemType Directory -Path $addonsDir -Force | Out-Null
    if (Test-Path $target) { Remove-Item $target -Recurse -Force }
    if ($Junction) {
        New-Item -ItemType Junction -Path $target -Target $src | Out-Null
        Write-Host "Linked $target -> $src"
    } else {
        Copy-Item -Path $src -Destination $target -Recurse -Force
        Write-Host "Copied $src -> $target"
    }
}
